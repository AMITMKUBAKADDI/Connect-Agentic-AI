"""Indexed PostgreSQL search across BOTH registered users (`profiles`) and uploaded placement records (`students`).

Keeps `public.profiles` (app signups) and `public.students` (uploaded PDF/Excel rows) cleanly separated:
- Registered users (`public.profiles`): searchable by name or email using B-tree (`idx_profiles_active_name`)
  + GIN trigram (`idx_profiles_full_name_trgm`, `idx_profiles_email_trgm`).
- Placement records (`public.students`): private per user (`user_id`), searchable by normalized name using
  B-tree (`idx_students_user_norm_name`) + GIN trigram (`idx_students_name_trgm`).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.college import College
from app.db.models.connection import ConnectionRequest
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.matching import StudentProfileMatch
from app.db.models.profile import Profile
from app.db.models.student import Student
from app.db.models.user_connection import UserConnection
from app.services.normalization_service import normalize_student_name


async def _enrich_students(
    session: AsyncSession,
    *,
    user_id: UUID,
    rows: list[tuple[Student, float]],
) -> list[dict[str, Any]]:
    if not rows:
        return []

    college_ids = {s.resolved_college_id for s, _ in rows if s.resolved_college_id is not None}
    colleges: dict[UUID, str] = {}
    if college_ids:
        c_rows = (await session.execute(select(College).where(College.id.in_(college_ids)))).scalars().all()
        colleges = {c.id: c.canonical_name for c in c_rows}

    results: list[dict[str, Any]] = []
    for student, sim_score in rows:
        match = (
            await session.execute(
                select(StudentProfileMatch)
                .where(StudentProfileMatch.student_id == student.id, StudentProfileMatch.user_id == user_id)
                .order_by(StudentProfileMatch.is_primary_candidate.desc(), StudentProfileMatch.evaluated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        lp: LinkedInProfile | None = None
        conn: ConnectionRequest | None = None
        if match is not None:
            if match.linkedin_profile_id:
                lp = (
                    await session.execute(select(LinkedInProfile).where(LinkedInProfile.id == match.linkedin_profile_id))
                ).scalar_one_or_none()
            conn = (
                await session.execute(
                    select(ConnectionRequest)
                    .where(
                        ConnectionRequest.user_id == user_id,
                        ConnectionRequest.student_id == student.id,
                        ConnectionRequest.match_id == match.id,
                    )
                    .order_by(ConnectionRequest.updated_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

        results.append(
            {
                "source": "placement_record",
                "profile_id": None,
                "is_self": False,
                "student_id": str(student.id),
                "document_id": str(student.document_id),
                "source_row_number": student.source_row_number,
                "original_name": student.original_name,
                "normalized_name": student.normalized_name,
                "email": student.source_email,
                "college_name": colleges.get(student.resolved_college_id) or student.original_college_name,
                "branch": student.branch,
                "graduation_year": student.graduation_year,
                "company_name": student.company_name,
                "is_duplicate_flagged": student.is_duplicate_flagged,
                "similarity_score": round(float(sim_score), 3),
                "match_id": str(match.id) if match else None,
                "college_match_status": match.college_match_status if match else "NOT_EVALUATED",
                "matching_decision": match.matching_decision if match else "USER_NOT_FOUND",
                "candidate_name": lp.full_name if lp else None,
                "profile_url": (lp.profile_url if lp else None) or student.source_linkedin_url,
                "connection_id": str(conn.id) if conn else None,
                "connection_status": conn.connection_status if conn else None,
                "user_connection_id": None,
                "user_connection_status": None,
                "user_connection_direction": None,
            }
        )
    return results


async def _search_registered_profiles(
    session: AsyncSession,
    *,
    user_id: UUID,
    raw_query: str,
    norm_q: str,
    limit: int,
) -> list[dict[str, Any]]:
    """Search active registered app accounts (`public.profiles`) by name or email.

    Returns ONLY safe directory fields (no preferences, settings, or secrets).
    """
    q_lower = raw_query.strip().lower()
    name_expr = func.lower(func.coalesce(Profile.full_name, ""))
    email_expr = func.lower(Profile.email)

    sim_expr = func.greatest(
        func.similarity(name_expr, norm_q),
        func.similarity(email_expr, q_lower),
    )
    match_rank = case(
        (or_(name_expr == norm_q, email_expr == q_lower), 0),
        (or_(name_expr.like(f"{norm_q}%"), email_expr.like(f"{q_lower}%")), 1),
        else_=2,
    )

    stmt = (
        select(Profile, sim_expr.label("sim"))
        .where(
            Profile.is_active.is_(True),
            or_(
                name_expr == norm_q,
                name_expr.like(f"{norm_q}%"),
                name_expr.op("%")(norm_q),
                name_expr.like(f"%{norm_q}%"),
                email_expr == q_lower,
                email_expr.like(f"{q_lower}%"),
                email_expr.op("%")(q_lower),
                email_expr.like(f"%{q_lower}%"),
            ),
        )
        .order_by(match_rank.asc(), sim_expr.desc(), name_expr.asc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).all())
    if not rows:
        return []

    college_ids = {p.college_id for p, _ in rows if p.college_id is not None}
    colleges: dict[UUID, str] = {}
    if college_ids:
        c_rows = (await session.execute(select(College).where(College.id.in_(college_ids)))).scalars().all()
        colleges = {c.id: c.canonical_name for c in c_rows}

    # Batch-fetch any existing in-app connection between current user and each matched profile
    profile_ids = [p.id for p, _ in rows if p.id != user_id]
    pair_map: dict[UUID, UserConnection] = {}
    if profile_ids:
        uc_rows = (
            await session.execute(
                select(UserConnection).where(
                    or_(
                        (UserConnection.requester_id == user_id) & (UserConnection.recipient_id.in_(profile_ids)),
                        (UserConnection.recipient_id == user_id) & (UserConnection.requester_id.in_(profile_ids)),
                    )
                )
            )
        ).scalars().all()
        for uc in uc_rows:
            peer_id = uc.recipient_id if uc.requester_id == user_id else uc.requester_id
            pair_map[peer_id] = uc

    results: list[dict[str, Any]] = []
    for profile, sim_score in rows:
        display_name = (profile.full_name or "").strip() or profile.email.split("@")[0]
        uc = pair_map.get(profile.id)
        uc_direction: str | None = None
        if uc is not None:
            uc_direction = "outgoing" if uc.requester_id == user_id else "incoming"
        results.append(
            {
                "source": "registered_user",
                "profile_id": str(profile.id),
                "is_self": profile.id == user_id,
                "student_id": None,
                "document_id": None,
                "source_row_number": None,
                "original_name": display_name,
                "normalized_name": normalize_student_name(display_name),
                "email": profile.email,
                "college_name": colleges.get(profile.college_id) if profile.college_id else None,
                "branch": profile.department,
                "graduation_year": profile.graduation_year,
                "company_name": None,
                "is_duplicate_flagged": False,
                "similarity_score": round(float(sim_score or 0.0), 3),
                "match_id": None,
                "college_match_status": uc.college_match_status if uc else None,
                "matching_decision": None,
                "candidate_name": None,
                "profile_url": profile.linkedin_profile_url,
                "connection_id": None,
                "connection_status": None,
                "user_connection_id": str(uc.id) if uc else None,
                "user_connection_status": uc.status if uc else None,
                "user_connection_direction": uc_direction,
            }
        )
    return results


async def search_students(
    session: AsyncSession,
    *,
    user_id: UUID,
    query: str,
    limit: int = 20,
) -> dict[str, Any]:
    """Search both user-owned placement records (`students`) and active registered users (`profiles`)."""
    raw_q = query.strip()
    norm_q = normalize_student_name(raw_q)
    bounded_limit = max(1, min(100, limit))
    if not raw_q or not norm_q:
        return {
            "query": query,
            "normalized_query": "",
            "count": 0,
            "placement_count": 0,
            "registered_user_count": 0,
            "results": [],
        }

    # 1. Search user's private uploaded placement records (`public.students`)
    sim_expr = func.similarity(Student.normalized_name, norm_q)
    match_rank = case(
        (Student.normalized_name == norm_q, 0),
        (Student.normalized_name.like(f"{norm_q}%"), 1),
        else_=2,
    )
    stmt = (
        select(Student, sim_expr.label("sim"))
        .where(
            Student.user_id == user_id,
            or_(
                Student.normalized_name == norm_q,
                Student.normalized_name.like(f"{norm_q}%"),
                Student.normalized_name.op("%")(norm_q),
                Student.normalized_name.like(f"%{norm_q}%"),
            ),
        )
        .order_by(match_rank.asc(), sim_expr.desc(), Student.normalized_name.asc())
        .limit(bounded_limit)
    )
    student_rows = list((await session.execute(stmt)).all())
    placement_results = await _enrich_students(
        session,
        user_id=user_id,
        rows=[(s, float(sim or 0.0)) for s, sim in student_rows],
    )

    # 2. Search active registered app users (`public.profiles`) — includes existing signups immediately!
    profile_results = await _search_registered_profiles(
        session,
        user_id=user_id,
        raw_query=raw_q,
        norm_q=norm_q,
        limit=bounded_limit,
    )

    combined = sorted(
        placement_results + profile_results,
        key=lambda item: (
            0 if item["source"] == "placement_record" else 1,
            -(item["similarity_score"] or 0.0),
            item["original_name"].lower(),
        ),
    )[:bounded_limit]

    return {
        "query": query,
        "normalized_query": norm_q,
        "count": len(combined),
        "placement_count": len(placement_results),
        "registered_user_count": len(profile_results),
        "results": combined,
    }
