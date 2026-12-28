"""Connection workflow, confirmation, history, job polling, and Excel report routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id, get_request_id
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.db.models.audit import AuditLog
from app.db.models.college import College
from app.db.models.connection import ALL_CONNECTION_STATUSES, ConnectionRequest, ConnectionStatusHistory
from app.db.models.document import ProcessingJob, UploadedDocument
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.matching import MutualConnectionCheck, StudentProfileMatch
from app.db.models.report import ExcelReport
from app.db.models.student import Student
from app.providers.storage import SupabaseStorageProvider
from app.schemas.common import PaginatedResponse
from app.schemas.connection import (
    ConnectionConfirmRequest,
    ConnectionHistoryResponse,
    ConnectionPrepareRequest,
    ConnectionRequestResponse,
    DocumentStatsResponse,
    ExcelReportResponse,
    ProcessingJobResponse,
    ReportDownloadResponse,
)
from app.services.report_service import build_excel_report_bytes

connections_router = APIRouter(prefix="/connections", tags=["Connections"])
jobs_router = APIRouter(prefix="/jobs", tags=["Processing Jobs"])
reports_router = APIRouter(tags=["Excel Reports & Stats"])


@connections_router.get("", response_model=PaginatedResponse[ConnectionRequestResponse])
async def list_connections(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    connection_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[ConnectionRequestResponse]:
    filters = [ConnectionRequest.user_id == user_id]
    if connection_status:
        filters.append(ConnectionRequest.connection_status == connection_status)
    total = int((await session.execute(select(func.count(ConnectionRequest.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(ConnectionRequest)
            .where(*filters)
            .order_by(ConnectionRequest.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse(items=[ConnectionRequestResponse.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@connections_router.post("/prepare", response_model=ConnectionRequestResponse, status_code=status.HTTP_201_CREATED)
async def prepare_connection_workflow(
    payload: ConnectionPrepareRequest,
    request: Request,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ConnectionRequestResponse:
    """Apply Scenarios 1 & 2 before preparing a REQUEST_PENDING action card (never fakes REQUEST_SENT)."""
    match = (
        await session.execute(
            select(StudentProfileMatch).where(StudentProfileMatch.id == payload.match_id, StudentProfileMatch.user_id == user_id)
        )
    ).scalar_one_or_none()
    if match is None:
        raise NotFoundError("Match record not found.", code="MATCH_NOT_FOUND")

    idem_key = f"match-{match.id}"
    existing = (
        await session.execute(
            select(ConnectionRequest).where(
                ConnectionRequest.user_id == user_id,
                ConnectionRequest.idempotency_key == idem_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return ConnectionRequestResponse.model_validate(existing)

    # Cross-document protection: same user + same verified LinkedIn profile already active/sent/connected
    if match.linkedin_profile_id is not None:
        active_dup = (
            await session.execute(
                select(ConnectionRequest).where(
                    ConnectionRequest.user_id == user_id,
                    ConnectionRequest.linkedin_profile_id == match.linkedin_profile_id,
                    ConnectionRequest.connection_status.in_(("ALREADY_CONNECTED", "REQUEST_PENDING", "REQUEST_SENT")),
                )
            )
        ).scalar_one_or_none()
        if active_dup is not None:
            raise ConflictError(
                f"A workflow with status '{active_dup.connection_status}' already exists for this LinkedIn profile.",
                code="DUPLICATE_CONNECTION_WORKFLOW",
                details={"existing_connection_id": str(active_dup.id)},
            )

    # Decide exact workflow status (strictly honoring college-first & Scenario 1!)
    if match.college_match_status != "MATCHED":
        next_status = match.college_match_status if match.college_match_status in ("COLLEGE_MISMATCH", "COLLEGE_UNVERIFIED") else "MANUAL_REVIEW_REQUIRED"
        action_mode = "none"
        reason = match.decision_reason or "Mandatory college matching did not pass."
    elif payload.existing_connection_status == "CONNECTED":
        next_status = "ALREADY_CONNECTED"
        action_mode = "none"
        reason = "User already connected; no new request initiated."
    elif payload.existing_connection_status == "STATUS_UNVERIFIED":
        next_status = "STATUS_UNVERIFIED"
        action_mode = "none"
        reason = "Existing connection status could not be verified; manual review required."
    elif match.matching_decision != "ELIGIBLE":
        next_status = match.matching_decision if match.matching_decision in ALL_CONNECTION_STATUSES else "SKIPPED"
        action_mode = "none"
        reason = match.decision_reason or "Validation condition did not pass."
    else:
        next_status = "REQUEST_PENDING"
        action_mode = "human_in_the_loop"
        reason = "Eligible candidate awaiting user confirmation after sending manually."

    conn_req = ConnectionRequest(
        user_id=user_id,
        student_id=match.student_id,
        match_id=match.id,
        linkedin_profile_id=match.linkedin_profile_id,
        processing_job_id=match.processing_job_id,
        idempotency_key=idem_key,
        existing_connection_status=payload.existing_connection_status,
        connection_status=next_status,
        action_mode=action_mode,
        message_draft=payload.message_draft,
        confirmed_by_user=payload.existing_connection_status == "CONNECTED",
        confirmed_at=datetime.now(tz=UTC) if payload.existing_connection_status == "CONNECTED" else None,
        skip_or_failure_reason=reason if next_status != "REQUEST_PENDING" else None,
        evidence={"prepared_from_decision": match.matching_decision},
    )
    session.add(conn_req)
    await session.flush()

    session.add(
        ConnectionStatusHistory(
            user_id=user_id,
            connection_request_id=conn_req.id,
            previous_status=None,
            new_status=next_status,
            reason=reason,
            actor_type="user",
            actor_id=user_id,
        )
    )
    session.add(
        AuditLog(
            user_id=user_id,
            actor_type="user",
            action="connection.prepare",
            resource_type="connection_request",
            resource_id=str(conn_req.id),
            request_id=get_request_id(request),
            outcome="success",
            details={"status": next_status},
        )
    )
    await session.commit()
    await session.refresh(conn_req)
    return ConnectionRequestResponse.model_validate(conn_req)


@connections_router.post("/{connection_id}/confirm", response_model=ConnectionRequestResponse)
async def confirm_connection_action(
    connection_id: UUID,
    payload: ConnectionConfirmRequest,
    request: Request,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ConnectionRequestResponse:
    """Confirm actual outcome — DB constraint refuses REQUEST_SENT without user confirm or provider ref."""
    conn_req = (
        await session.execute(
            select(ConnectionRequest).where(ConnectionRequest.id == connection_id, ConnectionRequest.user_id == user_id)
        )
    ).scalar_one_or_none()
    if conn_req is None:
        raise NotFoundError("Connection request not found.", code="CONNECTION_NOT_FOUND")

    if payload.action == "REQUEST_SENT" and not (payload.confirmed_by_user or payload.provider_reference_id):
        raise AppError(
            "REQUEST_SENT requires confirmed_by_user=true or a verified provider_reference_id.",
            code="UNVERIFIED_REQUEST_SENT",
        )

    prev = conn_req.connection_status
    now = datetime.now(tz=UTC)
    conn_req.connection_status = payload.action
    conn_req.confirmed_by_user = payload.confirmed_by_user
    conn_req.confirmed_at = now
    if payload.action == "REQUEST_SENT":
        conn_req.sent_at = now
        conn_req.provider_reference_id = payload.provider_reference_id
        conn_req.skip_or_failure_reason = None
    elif payload.action == "ALREADY_CONNECTED":
        conn_req.existing_connection_status = "CONNECTED"
        conn_req.skip_or_failure_reason = payload.reason or "User confirmed already connected."
    else:
        conn_req.skip_or_failure_reason = payload.reason

    session.add(
        ConnectionStatusHistory(
            user_id=user_id,
            connection_request_id=conn_req.id,
            previous_status=prev,
            new_status=payload.action,
            reason=payload.reason,
            actor_type="user",
            actor_id=user_id,
        )
    )
    session.add(
        AuditLog(
            user_id=user_id,
            actor_type="user",
            action="connection.confirm",
            resource_type="connection_request",
            resource_id=str(conn_req.id),
            request_id=get_request_id(request),
            outcome="success",
            details={"from": prev, "to": payload.action},
        )
    )
    await session.commit()
    await session.refresh(conn_req)
    return ConnectionRequestResponse.model_validate(conn_req)


@connections_router.get("/{connection_id}/history", response_model=list[ConnectionHistoryResponse])
async def get_connection_history(
    connection_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> list[ConnectionHistoryResponse]:
    rows = (
        await session.execute(
            select(ConnectionStatusHistory)
            .where(
                ConnectionStatusHistory.connection_request_id == connection_id,
                ConnectionStatusHistory.user_id == user_id,
            )
            .order_by(ConnectionStatusHistory.created_at.desc())
        )
    ).scalars().all()
    return [ConnectionHistoryResponse.model_validate(r) for r in rows]


@jobs_router.get("/{job_id}", response_model=ProcessingJobResponse)
async def get_job(
    job_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ProcessingJobResponse:
    job = (
        await session.execute(select(ProcessingJob).where(ProcessingJob.id == job_id, ProcessingJob.user_id == user_id))
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Processing job not found.", code="JOB_NOT_FOUND")
    return ProcessingJobResponse.model_validate(job)


async def _gather_report_rows(session: AsyncSession, *, user_id: UUID, document_id: UUID) -> list[dict]:
    students = (
        await session.execute(
            select(Student)
            .where(Student.user_id == user_id, Student.document_id == document_id)
            .order_by(Student.source_row_number.asc())
        )
    ).scalars().all()
    colleges = {c.id: c.canonical_name for c in (await session.execute(select(College))).scalars().all()}
    rows: list[dict] = []

    for s in students:
        match = (
            await session.execute(
                select(StudentProfileMatch)
                .where(StudentProfileMatch.student_id == s.id, StudentProfileMatch.user_id == user_id)
                .order_by(StudentProfileMatch.is_primary_candidate.desc(), StudentProfileMatch.evaluated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        lp = None
        mutual = None
        conn = None
        if match is not None:
            if match.linkedin_profile_id:
                lp = (
                    await session.execute(select(LinkedInProfile).where(LinkedInProfile.id == match.linkedin_profile_id))
                ).scalar_one_or_none()
            mutual = (
                await session.execute(
                    select(MutualConnectionCheck)
                    .where(MutualConnectionCheck.match_id == match.id, MutualConnectionCheck.user_id == user_id)
                    .order_by(MutualConnectionCheck.checked_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            conn = (
                await session.execute(
                    select(ConnectionRequest)
                    .where(
                        ConnectionRequest.student_id == s.id,
                        ConnectionRequest.user_id == user_id,
                        ConnectionRequest.match_id == match.id,
                    )
                    .order_by(ConnectionRequest.updated_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

        default_status = "MANUAL_REVIEW_REQUIRED"
        if match is not None:
            if match.matching_decision in ALL_CONNECTION_STATUSES:
                default_status = match.matching_decision

        rows.append(
            {
                "source_row_number": s.source_row_number,
                "raw_row_data": s.raw_row_data,
                "original_student_name": s.original_name,
                "normalized_student_name": s.normalized_name,
                "placement_college_name": colleges.get(s.resolved_college_id) or s.original_college_name or "",
                "candidate_profile_name": lp.full_name if lp else "",
                "candidate_profile_url": lp.profile_url if lp else "",
                "candidate_college_name": (colleges.get(lp.resolved_college_id) or lp.original_college_name or "") if lp else "",
                "college_matching_result": match.college_match_status if match else "NOT_EVALUATED",
                "college_match_method": match.college_match_method if match else "",
                "mutual_connection_result": mutual.check_status if mutual else "NOT_CHECKED",
                "mutual_count": mutual.mutual_count if mutual else "",
                "matching_evidence": {
                    "college": match.college_match_evidence if match else {},
                    "secondary": match.secondary_signals if match else {},
                    "mutual": mutual.evidence if mutual else {},
                },
                "final_matching_decision": match.matching_decision if match else "USER_NOT_FOUND",
                "connection_status": conn.connection_status if conn else default_status,
                "skip_or_failure_reason": (conn.skip_or_failure_reason if conn else None) or (match.decision_reason if match else "No matching candidate evaluated."),
                "processing_timestamp": (conn.updated_at if conn else (match.evaluated_at if match else s.updated_at)).isoformat(),
            }
        )
    return rows


@reports_router.post("/documents/{document_id}/reports/excel", response_model=ExcelReportResponse, status_code=status.HTTP_201_CREATED)
async def generate_excel_report(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExcelReportResponse:
    doc = (
        await session.execute(
            select(UploadedDocument).where(UploadedDocument.id == document_id, UploadedDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")

    latest_ver = (
        await session.execute(
            select(func.coalesce(func.max(ExcelReport.report_version), 0)).where(
                ExcelReport.document_id == document_id, ExcelReport.user_id == user_id
            )
        )
    ).scalar_one()
    next_version = int(latest_ver) + 1

    rows = await _gather_report_rows(session, user_id=user_id, document_id=document_id)
    xlsx_bytes, summary_counts = build_excel_report_bytes(
        document_filename=doc.original_filename,
        original_headers=list(doc.original_headers or []),
        rows=rows,
        rule_snapshot={"college_first": True},
        report_version=next_version,
    )

    storage = SupabaseStorageProvider(settings)
    storage_path = storage.build_report_path(user_id, document_id, next_version)
    filename = f"rvce_report_{document_id.hex[:8]}_v{next_version}.xlsx"
    storage.upload_bytes(
        bucket=settings.supabase_reports_bucket,
        path=storage_path,
        data=xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    report = ExcelReport(
        user_id=user_id,
        document_id=document_id,
        storage_bucket=settings.supabase_reports_bucket,
        storage_path=storage_path,
        filename=filename,
        total_students=len(rows),
        summary_counts=summary_counts,
        report_version=next_version,
    )
    session.add(report)
    await session.commit()
    await session.refresh(report)
    return ExcelReportResponse.model_validate(report)


@reports_router.get("/documents/{document_id}/reports", response_model=list[ExcelReportResponse])
async def list_document_reports(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> list[ExcelReportResponse]:
    rows = (
        await session.execute(
            select(ExcelReport)
            .where(ExcelReport.document_id == document_id, ExcelReport.user_id == user_id)
            .order_by(ExcelReport.report_version.desc())
        )
    ).scalars().all()
    return [ExcelReportResponse.model_validate(r) for r in rows]


@reports_router.get("/reports/{report_id}/download", response_model=ReportDownloadResponse)
async def download_report(
    report_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReportDownloadResponse:
    report = (
        await session.execute(select(ExcelReport).where(ExcelReport.id == report_id, ExcelReport.user_id == user_id))
    ).scalar_one_or_none()
    if report is None:
        raise NotFoundError("Report not found.", code="REPORT_NOT_FOUND")
    signed_url = SupabaseStorageProvider(settings).create_signed_download_url(
        bucket=report.storage_bucket, path=report.storage_path
    )
    return ReportDownloadResponse(
        report_id=report.id,
        filename=report.filename,
        signed_url=signed_url,
        expires_in_seconds=settings.signed_url_ttl_seconds,
    )


@reports_router.get("/documents/{document_id}/stats", response_model=DocumentStatsResponse)
async def get_document_stats(
    document_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> DocumentStatsResponse:
    rows = await _gather_report_rows(session, user_id=user_id, document_id=document_id)
    counts = {st: 0 for st in ALL_CONNECTION_STATUSES}
    for r in rows:
        st = r["connection_status"]
        if st in counts:
            counts[st] += 1
    return DocumentStatsResponse(document_id=document_id, total_students=len(rows), status_counts=counts)
