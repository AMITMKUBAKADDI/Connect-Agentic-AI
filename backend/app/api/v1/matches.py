"""College-first batch matching, mutual-connection verification, and manual match review routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.college import College, CollegeAlias
from app.db.models.document import ProcessingJob, UploadedDocument
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.matching import MutualConnectionCheck, StudentProfileMatch
from app.db.models.profile import UserNetworkingSettings
from app.db.models.student import Student
from app.schemas.common import PaginatedResponse
from app.schemas.matching import (
    BatchMatchResponse,
    MatchResponse,
    MatchReviewRequest,
    MutualCheckCreateRequest,
    MutualCheckResponse,
)
from app.services.matching_service import (
    decide_match_outcome,
    evaluate_college_match,
    evaluate_mutual_connection_rule,
    evaluate_secondary_signals,
)

router = APIRouter(tags=["Matching & Mutual Verification"])


async def _load_maps(session: AsyncSession) -> tuple[dict[str, tuple[UUID, str]], dict[str, tuple[UUID, str]]]:
    colleges = (await session.execute(select(College).where(College.is_active.is_(True)))).scalars().all()
    aliases = (await session.execute(select(CollegeAlias).where(CollegeAlias.is_active.is_(True)))).scalars().all()
    id_to_name = {c.id: c.canonical_name for c in colleges}
    return (
        {c.normalized_name: (c.id, c.canonical_name) for c in colleges},
        {a.normalized_alias: (a.college_id, id_to_name[a.college_id]) for a in aliases if a.college_id in id_to_name},
    )


@router.post("/documents/{document_id}/match", response_model=BatchMatchResponse)
async def run_batch_matching(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> BatchMatchResponse:
    """Idempotently run college-first matching for all approved students in a document."""
    doc = (
        await session.execute(
            select(UploadedDocument).where(UploadedDocument.id == document_id, UploadedDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")

    students = (
        await session.execute(
            select(Student)
            .where(Student.document_id == document_id, Student.user_id == user_id)
            .order_by(Student.source_row_number.asc())
        )
    ).scalars().all()

    settings_row = (
        await session.execute(select(UserNetworkingSettings).where(UserNetworkingSettings.user_id == user_id))
    ).scalar_one_or_none()
    rule_type = settings_row.mutual_rule_type if settings_row else "UNCONFIGURED"
    min_mutual = settings_row.min_mutual_connections if settings_row else None

    job = ProcessingJob(
        user_id=user_id,
        document_id=document_id,
        job_type="STUDENT_MATCHING",
        status="RUNNING",
        idempotency_key=f"match-{document_id}-{uuid4().hex[:8]}",
        total_items=len(students),
        config_snapshot={"mutual_rule_type": rule_type, "min_mutual_connections": min_mutual, "college_first": True},
        started_at=datetime.now(tz=UTC),
        attempt_count=1,
    )
    session.add(job)
    await session.flush()

    canonical_map, alias_map = await _load_maps(session)
    candidates = (
        await session.execute(select(LinkedInProfile).where(LinkedInProfile.user_id == user_id))
    ).scalars().all()

    by_name: dict[str, list[LinkedInProfile]] = {}
    for cand in candidates:
        by_name.setdefault(cand.normalized_name, []).append(cand)

    evaluated = 0
    eligible = 0
    mismatched = 0
    unverified = 0
    not_found = 0

    for student in students:
        matched_cands = by_name.get(student.normalized_name, [])
        if not matched_cands:
            existing_nf = (
                await session.execute(
                    select(StudentProfileMatch).where(
                        StudentProfileMatch.student_id == student.id,
                        StudentProfileMatch.linkedin_profile_id.is_(None),
                        StudentProfileMatch.matching_decision == "USER_NOT_FOUND",
                    )
                )
            ).scalar_one_or_none()
            if existing_nf is None:
                session.add(
                    StudentProfileMatch(
                        user_id=user_id,
                        student_id=student.id,
                        linkedin_profile_id=None,
                        processing_job_id=job.id,
                        college_match_status="NOT_EVALUATED",
                        college_match_method="NONE",
                        matching_decision="USER_NOT_FOUND",
                        decision_reason="No candidate LinkedIn profile registered matching this student.",
                    )
                )
            not_found += 1
            continue

        for cand in matched_cands:
            c_eval = evaluate_college_match(
                student_college_raw=student.original_college_name,
                candidate_college_raw=cand.original_college_name,
                student_resolved_id=student.resolved_college_id,
                candidate_resolved_id=cand.resolved_college_id,
                canonical_map=canonical_map,
                alias_map=alias_map,
            )
            signals = evaluate_secondary_signals(
                student_name=student.original_name,
                candidate_name=cand.full_name,
                student_branch=student.branch,
                candidate_branch=cand.branch,
                student_grad_year=student.graduation_year,
                candidate_grad_year=cand.graduation_year,
                student_company=student.company_name,
                candidate_company=cand.current_company,
            )

            existing_match = (
                await session.execute(
                    select(StudentProfileMatch).where(
                        StudentProfileMatch.student_id == student.id,
                        StudentProfileMatch.linkedin_profile_id == cand.id,
                    )
                )
            ).scalar_one_or_none()

            # Check latest mutual verification if college passed
            mutual_eval = None
            if c_eval.status == "MATCHED" and existing_match is not None:
                latest_mc = (
                    await session.execute(
                        select(MutualConnectionCheck)
                        .where(MutualConnectionCheck.match_id == existing_match.id)
                        .order_by(MutualConnectionCheck.checked_at.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if latest_mc is not None:
                    mutual_eval = evaluate_mutual_connection_rule(
                        rule_type=rule_type,
                        min_mutual_connections=min_mutual,
                        mutual_count=latest_mc.mutual_count,
                        data_source=latest_mc.data_source,
                    )

            decision, reason = decide_match_outcome(college_eval=c_eval, mutual_eval=mutual_eval)
            if existing_match is None:
                session.add(
                    StudentProfileMatch(
                        user_id=user_id,
                        student_id=student.id,
                        linkedin_profile_id=cand.id,
                        processing_job_id=job.id,
                        college_match_status=c_eval.status,
                        college_match_method=c_eval.method,
                        college_match_evidence=c_eval.evidence,
                        secondary_signals=signals,
                        matching_decision=decision,
                        decision_reason=reason,
                    )
                )
            else:
                existing_match.processing_job_id = job.id
                existing_match.college_match_status = c_eval.status
                existing_match.college_match_method = c_eval.method
                existing_match.college_match_evidence = c_eval.evidence
                existing_match.secondary_signals = signals
                existing_match.matching_decision = decision
                existing_match.decision_reason = reason
                existing_match.evaluated_at = datetime.now(tz=UTC)

            evaluated += 1
            if decision == "ELIGIBLE":
                eligible += 1
            elif decision == "COLLEGE_MISMATCH":
                mismatched += 1
            elif decision == "COLLEGE_UNVERIFIED":
                unverified += 1

    job.processed_items = len(students)
    job.succeeded_items = eligible
    job.skipped_items = mismatched + unverified + not_found
    job.status = "COMPLETED"
    job.completed_at = datetime.now(tz=UTC)
    await session.commit()

    return BatchMatchResponse(
        job_id=job.id,
        processed_students=len(students),
        matches_evaluated=evaluated,
        eligible_count=eligible,
        college_mismatch_count=mismatched,
        college_unverified_count=unverified,
        user_not_found_count=not_found,
    )


@router.get("/documents/{document_id}/matches", response_model=PaginatedResponse[MatchResponse])
async def list_document_matches(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    college_match_status: str | None = Query(default=None),
    matching_decision: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[MatchResponse]:
    filters = [Student.document_id == document_id, StudentProfileMatch.user_id == user_id]
    if college_match_status:
        filters.append(StudentProfileMatch.college_match_status == college_match_status)
    if matching_decision:
        filters.append(StudentProfileMatch.matching_decision == matching_decision)

    total = int(
        (
            await session.execute(
                select(func.count(StudentProfileMatch.id))
                .join(Student, Student.id == StudentProfileMatch.student_id)
                .where(*filters)
            )
        ).scalar_one()
    )
    rows = (
        await session.execute(
            select(StudentProfileMatch)
            .join(Student, Student.id == StudentProfileMatch.student_id)
            .where(*filters)
            .order_by(Student.source_row_number.asc(), StudentProfileMatch.evaluated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse(items=[MatchResponse.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/matches/{match_id}/mutual-check", response_model=MutualCheckResponse, status_code=status.HTTP_201_CREATED)
async def record_mutual_connection_check(
    match_id: UUID,
    payload: MutualCheckCreateRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> MutualCheckResponse:
    match = (
        await session.execute(
            select(StudentProfileMatch).where(StudentProfileMatch.id == match_id, StudentProfileMatch.user_id == user_id)
        )
    ).scalar_one_or_none()
    if match is None or match.linkedin_profile_id is None:
        raise NotFoundError("Candidate match not found.", code="MATCH_NOT_FOUND")
    if match.college_match_status != "MATCHED":
        raise ConflictError(
            "Priority-1 college verification must pass before checking mutual connections.",
            code="COLLEGE_FIRST_REQUIRED",
        )

    settings_row = (
        await session.execute(select(UserNetworkingSettings).where(UserNetworkingSettings.user_id == user_id))
    ).scalar_one_or_none()
    rule_type = settings_row.mutual_rule_type if settings_row else "UNCONFIGURED"
    min_mutual = settings_row.min_mutual_connections if settings_row else None

    m_eval = evaluate_mutual_connection_rule(
        rule_type=rule_type,
        min_mutual_connections=min_mutual,
        mutual_count=payload.mutual_count,
        data_source=payload.data_source,
    )
    check = MutualConnectionCheck(
        user_id=user_id,
        match_id=match.id,
        linkedin_profile_id=match.linkedin_profile_id,
        check_status=m_eval.check_status,
        mutual_count=payload.mutual_count,
        configured_rule_type=rule_type,
        configured_threshold=1 if rule_type == "AT_LEAST_ONE" else min_mutual,
        data_source=payload.data_source,
        evidence={**m_eval.evidence, "note": payload.evidence_note or ""},
    )
    session.add(check)

    if m_eval.check_status == "PASSED":
        match.matching_decision = "ELIGIBLE"
    else:
        match.matching_decision = m_eval.check_status
    match.decision_reason = m_eval.reason

    await session.commit()
    await session.refresh(check)
    return MutualCheckResponse.model_validate(check)


@router.post("/matches/{match_id}/review", response_model=MatchResponse)
async def review_match(
    match_id: UUID,
    payload: MatchReviewRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> MatchResponse:
    match = (
        await session.execute(
            select(StudentProfileMatch).where(StudentProfileMatch.id == match_id, StudentProfileMatch.user_id == user_id)
        )
    ).scalar_one_or_none()
    if match is None:
        raise NotFoundError("Match not found.", code="MATCH_NOT_FOUND")

    if payload.manual_confirm_college and payload.decision == "APPROVED":
        match.college_match_status = "MATCHED"
        match.college_match_method = "MANUAL_CONFIRMED"
        match.college_match_evidence = {
            **match.college_match_evidence,
            "manual_confirmation": payload.reason or "Confirmed by authenticated user.",
        }

    if payload.decision == "APPROVED" and match.college_match_status != "MATCHED":
        raise ConflictError(
            "Cannot approve a candidate match whose college is not MATCHED.",
            code="COLLEGE_FIRST_VIOLATION",
        )

    match.user_review_status = payload.decision
    match.reviewed_by = user_id
    match.reviewed_at = datetime.now(tz=UTC)
    if payload.decision == "REJECTED":
        match.matching_decision = "SKIPPED"
        match.decision_reason = payload.reason or "Rejected by user during review."
    await session.commit()
    await session.refresh(match)
    return MatchResponse.model_validate(match)
