"""Student correction, duplicate lookup, and manual LinkedIn candidate registration routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.college import College, CollegeAlias
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.student import Student
from app.schemas.document import StudentResponse, StudentUpdateRequest
from app.schemas.matching import CandidateProfileCreateRequest, LinkedInProfileResponse
from app.services.matching_service import resolve_college_in_lookup
from app.services.normalization_service import normalize_college_name, normalize_student_name
from app.services.search_service import search_students
from app.services.url_utils import canonicalize_linkedin_url

router = APIRouter(prefix="/students", tags=["Students & Candidates"])


@router.get("/search", response_model=dict)
async def search_students_endpoint(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    q: str = Query(..., min_length=1, max_length=120, description="Student name query"),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict:
    """Search the authenticated user's students using indexed PostgreSQL lookup (B-tree + pg_trgm)."""
    return await search_students(session, user_id=user_id, query=q, limit=limit)


async def _get_owned_student(session: AsyncSession, student_id: UUID, user_id: UUID) -> Student:
    student = (
        await session.execute(select(Student).where(Student.id == student_id, Student.user_id == user_id))
    ).scalar_one_or_none()
    if student is None:
        raise NotFoundError("Student record not found.", code="STUDENT_NOT_FOUND")
    return student


async def _resolve_college_id(session: AsyncSession, raw_name: str | None) -> UUID | None:
    if not raw_name:
        return None
    colleges = (await session.execute(select(College).where(College.is_active.is_(True)))).scalars().all()
    aliases = (await session.execute(select(CollegeAlias).where(CollegeAlias.is_active.is_(True)))).scalars().all()
    id_to_name = {c.id: c.canonical_name for c in colleges}
    c_map = {c.normalized_name: (c.id, c.canonical_name) for c in colleges}
    a_map = {a.normalized_alias: (a.college_id, id_to_name[a.college_id]) for a in aliases if a.college_id in id_to_name}
    return resolve_college_in_lookup(raw_name, canonical_map=c_map, alias_map=a_map).college_id


@router.patch("/{student_id}", response_model=StudentResponse)
async def update_student(
    student_id: UUID,
    payload: StudentUpdateRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> StudentResponse:
    student = await _get_owned_student(session, student_id, user_id)
    updates = payload.model_dump(exclude_unset=True)

    if "original_name" in updates and updates["original_name"]:
        student.original_name = updates["original_name"].strip()
        student.normalized_name = normalize_student_name(student.original_name)
    if "original_college_name" in updates:
        raw_col = updates["original_college_name"]
        student.original_college_name = raw_col.strip() if raw_col else None
        student.normalized_college_name = normalize_college_name(raw_col) if raw_col else None
        student.resolved_college_id = await _resolve_college_id(session, student.original_college_name)
    for field in ("branch", "graduation_year", "company_name", "job_title", "source_email", "source_linkedin_url"):
        if field in updates:
            setattr(student, field, updates[field])
    if "user_approved" in updates and updates["user_approved"] is not None:
        student.user_approved = bool(updates["user_approved"])
        student.validation_status = "APPROVED" if student.user_approved else "PENDING_REVIEW"
        student.approved_at = datetime.now(tz=UTC) if student.user_approved else None

    await session.commit()
    await session.refresh(student)
    return StudentResponse.model_validate(student)


@router.get("/{student_id}/duplicates", response_model=list[StudentResponse])
async def get_duplicate_siblings(
    student_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> list[StudentResponse]:
    student = await _get_owned_student(session, student_id, user_id)
    if not student.normalized_name:
        return []
    rows = (
        await session.execute(
            select(Student)
            .where(
                Student.user_id == user_id,
                Student.document_id == student.document_id,
                Student.normalized_name == student.normalized_name,
                Student.id != student.id,
            )
            .order_by(Student.source_row_number.asc())
        )
    ).scalars().all()
    return [StudentResponse.model_validate(r) for r in rows]


@router.post("/{student_id}/candidates", response_model=LinkedInProfileResponse, status_code=status.HTTP_201_CREATED)
async def add_candidate_profile(
    student_id: UUID,
    payload: CandidateProfileCreateRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> LinkedInProfileResponse:
    """Register an authorized or user-provided candidate LinkedIn profile (zero scraping)."""
    await _get_owned_student(session, student_id, user_id)
    canonical_url = canonicalize_linkedin_url(payload.profile_url)

    if canonical_url:
        existing = (
            await session.execute(
                select(LinkedInProfile).where(
                    LinkedInProfile.user_id == user_id,
                    LinkedInProfile.canonical_profile_url == canonical_url,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                "A candidate profile with this canonical LinkedIn URL already exists.",
                code="CANDIDATE_ALREADY_EXISTS",
                details={"linkedin_profile_id": str(existing.id)},
            )

    profile = LinkedInProfile(
        user_id=user_id,
        provider_type=payload.provider_type,
        external_profile_id=payload.external_profile_id,
        profile_url=payload.profile_url,
        canonical_profile_url=canonical_url,
        full_name=payload.full_name.strip(),
        normalized_name=normalize_student_name(payload.full_name),
        headline=payload.headline,
        current_company=payload.current_company,
        original_college_name=payload.original_college_name.strip() if payload.original_college_name else None,
        normalized_college_name=normalize_college_name(payload.original_college_name) if payload.original_college_name else None,
        resolved_college_id=await _resolve_college_id(session, payload.original_college_name),
        branch=payload.branch,
        graduation_year=payload.graduation_year,
        raw_evidence=payload.raw_evidence,
    )
    session.add(profile)
    await session.commit()
    await session.refresh(profile)
    return LinkedInProfileResponse.model_validate(profile)
