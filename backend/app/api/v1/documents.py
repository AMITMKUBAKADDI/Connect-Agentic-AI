"""Document upload, listing, extraction review, and bulk student approval endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id, get_request_id
from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.audit import AuditLog
from app.db.models.college import College, CollegeAlias
from app.db.models.document import ProcessingJob, UploadedDocument
from app.db.models.student import Student
from app.providers.storage import SupabaseStorageProvider
from app.schemas.common import PaginatedResponse
from app.schemas.document import (
    BulkStudentApproveRequest,
    DocumentResponse,
    DocumentUploadResponse,
    StudentResponse,
)
from app.services.extraction_service import extract_students_from_bytes, validate_uploaded_file
from app.services.matching_service import resolve_college_in_lookup

router = APIRouter(prefix="/documents", tags=["Documents"])


async def _load_college_maps(session: AsyncSession) -> tuple[dict[str, tuple[UUID, str]], dict[str, tuple[UUID, str]]]:
    colleges = (await session.execute(select(College).where(College.is_active.is_(True)))).scalars().all()
    aliases = (await session.execute(select(CollegeAlias).where(CollegeAlias.is_active.is_(True)))).scalars().all()
    id_to_name = {c.id: c.canonical_name for c in colleges}
    canonical_map = {c.normalized_name: (c.id, c.canonical_name) for c in colleges}
    alias_map = {a.normalized_alias: (a.college_id, id_to_name[a.college_id]) for a in aliases if a.college_id in id_to_name}
    return canonical_map, alias_map


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_placement_document(
    request: Request,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
    allow_duplicate_file: bool = Query(default=False),
) -> DocumentUploadResponse:
    """Validate, store in private Supabase Storage, deterministically extract, and flag duplicates."""
    raw_bytes = await file.read()
    validated = validate_uploaded_file(
        file.filename or "",
        raw_bytes,
        max_size_bytes=settings.max_upload_size_bytes,
    )

    # Check duplicate upload by SHA-256 within the same user
    if not allow_duplicate_file:
        dup_stmt = select(UploadedDocument).where(
            UploadedDocument.user_id == user_id,
            UploadedDocument.sha256_checksum == validated.sha256_checksum,
        )
        existing = (await session.execute(dup_stmt)).scalars().first()
        if existing is not None:
            raise ConflictError(
                "This exact file was already uploaded. Pass allow_duplicate_file=true to import a fresh batch.",
                code="DUPLICATE_DOCUMENT",
                details={"existing_document_id": str(existing.id), "filename": existing.original_filename},
            )

    doc_id = uuid4()
    storage = SupabaseStorageProvider(settings)
    storage_path = storage.build_document_path(user_id, doc_id, validated.filename)
    storage.upload_bytes(
        bucket=settings.supabase_docs_bucket,
        path=storage_path,
        data=raw_bytes,
        content_type=validated.mime_type,
    )

    doc = UploadedDocument(
        id=doc_id,
        user_id=user_id,
        storage_bucket=settings.supabase_docs_bucket,
        storage_path=storage_path,
        original_filename=validated.filename,
        file_extension=validated.extension,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        sha256_checksum=validated.sha256_checksum,
        processing_status="EXTRACTING",
    )
    job = ProcessingJob(
        user_id=user_id,
        document_id=doc_id,
        job_type="DOCUMENT_EXTRACTION",
        status="RUNNING",
        idempotency_key=f"extract-{doc_id}",
        started_at=datetime.now(tz=UTC),
        attempt_count=1,
    )
    session.add(doc)
    session.add(job)
    await session.flush()

    extraction = extract_students_from_bytes(validated.extension, raw_bytes)
    canonical_map, alias_map = await _load_college_maps(session)

    for rec in extraction.records:
        c_res = resolve_college_in_lookup(rec.original_college_name, canonical_map=canonical_map, alias_map=alias_map)
        session.add(
            Student(
                user_id=user_id,
                document_id=doc_id,
                source_row_number=rec.source_row_number,
                original_name=rec.original_name,
                normalized_name=rec.normalized_name,
                original_college_name=rec.original_college_name,
                normalized_college_name=rec.normalized_college_name,
                resolved_college_id=c_res.college_id,
                branch=rec.branch,
                graduation_year=rec.graduation_year,
                company_name=rec.company_name,
                job_title=rec.job_title,
                source_email=rec.source_email,
                source_linkedin_url=rec.source_linkedin_url,
                raw_row_data=rec.raw_row_data,
                extraction_method=rec.extraction_method,
                validation_status=rec.validation_status,
                validation_errors=rec.validation_errors,
                possible_duplicate_group_key=rec.possible_duplicate_group_key,
                is_duplicate_flagged=rec.is_duplicate_flagged,
            )
        )

    now = datetime.now(tz=UTC)
    doc.original_headers = extraction.original_headers
    doc.total_rows_detected = extraction.total_rows_detected
    doc.valid_rows_count = extraction.valid_rows_count
    doc.invalid_rows_count = extraction.invalid_rows_count
    doc.duplicate_rows_count = extraction.duplicate_rows_count
    doc.error_summary = extraction.extraction_warnings
    doc.processing_status = "REVIEW_REQUIRED" if extraction.records else "COMPLETED_WITH_ERRORS"
    doc.processed_at = now

    job.total_items = extraction.total_rows_detected
    job.processed_items = extraction.total_rows_detected
    job.succeeded_items = extraction.valid_rows_count
    job.failed_items = extraction.invalid_rows_count
    job.status = "COMPLETED_WITH_ERRORS" if extraction.invalid_rows_count > 0 else "COMPLETED"
    job.completed_at = now

    session.add(
        AuditLog(
            user_id=user_id,
            actor_type="user",
            action="document.upload",
            resource_type="uploaded_document",
            resource_id=str(doc_id),
            request_id=get_request_id(request),
            outcome="success",
            details={
                "filename": validated.filename,
                "total_rows": extraction.total_rows_detected,
                "invalid_rows": extraction.invalid_rows_count,
                "duplicates_flagged": extraction.duplicate_rows_count,
            },
        )
    )
    await session.commit()
    await session.refresh(doc)
    return DocumentUploadResponse(
        document=DocumentResponse.model_validate(doc),
        job_id=job.id,
        warnings=extraction.extraction_warnings,
    )


@router.get("", response_model=PaginatedResponse[DocumentResponse])
async def list_documents(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[DocumentResponse]:
    total = int(
        (await session.execute(select(func.count(UploadedDocument.id)).where(UploadedDocument.user_id == user_id))).scalar_one()
    )
    rows = (
        await session.execute(
            select(UploadedDocument)
            .where(UploadedDocument.user_id == user_id)
            .order_by(UploadedDocument.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse(items=[DocumentResponse.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> DocumentResponse:
    doc = (
        await session.execute(
            select(UploadedDocument).where(UploadedDocument.id == document_id, UploadedDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")
    return DocumentResponse.model_validate(doc)


@router.get("/{document_id}/students", response_model=PaginatedResponse[StudentResponse])
async def list_document_students(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    validation_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[StudentResponse]:
    filters = [Student.document_id == document_id, Student.user_id == user_id]
    if validation_status:
        filters.append(Student.validation_status == validation_status)
    total = int((await session.execute(select(func.count(Student.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(Student).where(*filters).order_by(Student.source_row_number.asc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse(items=[StudentResponse.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/{document_id}/students/approve", response_model=dict)
async def bulk_approve_students(
    document_id: UUID,
    payload: BulkStudentApproveRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    rows = (
        await session.execute(
            select(Student).where(
                Student.document_id == document_id,
                Student.user_id == user_id,
                Student.id.in_(payload.student_ids),
            )
        )
    ).scalars().all()
    now = datetime.now(tz=UTC)
    for student in rows:
        student.user_approved = payload.approved
        student.validation_status = "APPROVED" if payload.approved else "REJECTED"
        student.approved_at = now if payload.approved else None

    doc = (
        await session.execute(
            select(UploadedDocument).where(UploadedDocument.id == document_id, UploadedDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is not None and payload.approved and rows:
        doc.processing_status = "APPROVED"

    await session.commit()
    return {"updated_count": len(rows), "approved": payload.approved}
