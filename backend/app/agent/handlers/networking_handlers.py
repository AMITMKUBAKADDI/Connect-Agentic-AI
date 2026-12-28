"""Real Step 2.5 networking domain handlers invoked safely via `execute_capability`."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.connections import _gather_report_rows
from app.core.config import Settings
from app.db.models.college import College
from app.db.models.connection import ALL_CONNECTION_STATUSES, ConnectionRequest, ConnectionStatusHistory
from app.db.models.document import UploadedDocument
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.matching import StudentProfileMatch
from app.db.models.report import ExcelReport
from app.db.models.student import Student
from app.providers.storage import SupabaseStorageProvider
from app.schemas.profile import ProfileUpdateRequest
from app.services.normalization_service import normalize_college_name
from app.services.profile_service import ProfileService
from app.services.report_service import build_excel_report_bytes
from app.services.search_service import search_students
from app.services.user_connection_service import list_my_user_connections, send_user_connection_request


def _parse_optional_uuid(raw: Any) -> UUID | None:
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except (ValueError, TypeError):
        return None


async def handle_list_documents(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(UploadedDocument)
            .where(UploadedDocument.user_id == user_id)
            .order_by(UploadedDocument.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return {
        "handler": "list_documents",
        "count": len(rows),
        "documents": [
            {
                "document_id": str(d.id),
                "filename": d.original_filename,
                "status": d.processing_status,
                "total_rows": d.total_rows_detected,
                "valid_rows": d.valid_rows_count,
                "invalid_rows": d.invalid_rows_count,
                "duplicate_rows": d.duplicate_rows_count,
            }
            for d in rows
        ],
    }


async def handle_list_college_matched_students(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    college_query = normalize_college_name(arguments.get("college_query"))
    doc_id = _parse_optional_uuid(arguments.get("document_id"))

    filters = [
        StudentProfileMatch.user_id == user_id,
        StudentProfileMatch.college_match_status == "MATCHED",
    ]
    if doc_id is not None:
        filters.append(Student.document_id == doc_id)

    rows = (
        await session.execute(
            select(StudentProfileMatch, Student, LinkedInProfile, College)
            .join(Student, Student.id == StudentProfileMatch.student_id)
            .outerjoin(LinkedInProfile, LinkedInProfile.id == StudentProfileMatch.linkedin_profile_id)
            .outerjoin(College, College.id == Student.resolved_college_id)
            .where(*filters)
            .order_by(Student.source_row_number.asc())
            .limit(50)
        )
    ).all()

    items: list[dict[str, Any]] = []
    for match, student, lp, college in rows:
        canonical = college.canonical_name if college else (student.original_college_name or "")
        if college_query:
            hay = " ".join([
                normalize_college_name(canonical),
                normalize_college_name(student.original_college_name),
                normalize_college_name(lp.original_college_name if lp else ""),
            ])
            if college_query not in hay:
                # Also match short code (e.g. "rvce")
                if not (college and college.short_code and college_query == college.short_code.lower()):
                    continue
        items.append(
            {
                "student_name": student.original_name,
                "placement_college": canonical,
                "candidate_name": lp.full_name if lp else None,
                "candidate_url": lp.profile_url if lp else None,
                "company": student.company_name,
                "college_match_method": match.college_match_method,
                "matching_decision": match.matching_decision,
            }
        )

    return {
        "handler": "list_college_matched_students",
        "college_filter": arguments.get("college_query"),
        "count": len(items),
        "students": items,
    }


async def handle_list_already_connected(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(ConnectionRequest, Student, LinkedInProfile)
            .join(Student, Student.id == ConnectionRequest.student_id)
            .outerjoin(LinkedInProfile, LinkedInProfile.id == ConnectionRequest.linkedin_profile_id)
            .where(
                ConnectionRequest.user_id == user_id,
                ConnectionRequest.connection_status == "ALREADY_CONNECTED",
            )
            .order_by(ConnectionRequest.updated_at.desc())
            .limit(50)
        )
    ).all()
    placement_items = [
        {
            "source": "placement_record",
            "student_name": student.original_name,
            "company": student.company_name,
            "profile_url": lp.profile_url if lp else None,
            "confirmed_at": conn.confirmed_at.isoformat() if conn.confirmed_at else None,
        }
        for conn, student, lp in rows
    ]

    # Also include accepted in-app connections between registered users (`public.user_connections`)
    user_conns = await list_my_user_connections(session, user_id=user_id)
    in_app_items = [
        {
            "source": "registered_user",
            "name": item["peer_name"],
            "email": item["peer_email"],
            "college": item["peer_college"],
            "college_match_status": item["college_match_status"],
            "profile_url": item["peer_linkedin_url"],
            "connected_at": item["responded_at"] or item["created_at"],
        }
        for item in user_conns["connected"]
    ]

    return {
        "handler": "list_already_connected",
        "count": len(placement_items) + len(in_app_items),
        "in_app_connected_count": len(in_app_items),
        "placement_connected_count": len(placement_items),
        "in_app_connections": in_app_items,
        "students": placement_items,
    }


async def handle_get_status_summary(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    doc_id = _parse_optional_uuid(arguments.get("document_id"))
    filters = [ConnectionRequest.user_id == user_id]
    if doc_id is not None:
        filters.append(Student.document_id == doc_id)

    counts = {st: 0 for st in ALL_CONNECTION_STATUSES}
    rows = (
        await session.execute(
            select(ConnectionRequest.connection_status, func.count(ConnectionRequest.id))
            .join(Student, Student.id == ConnectionRequest.student_id)
            .where(*filters)
            .group_by(ConnectionRequest.connection_status)
        )
    ).all()
    total = 0
    for st, cnt in rows:
        counts[st] = int(cnt)
        total += int(cnt)

    user_conns = await list_my_user_connections(session, user_id=user_id)
    in_app_summary = {
        "incoming_pending": len(user_conns["incoming"]),
        "outgoing_pending": len(user_conns["outgoing"]),
        "connected": len(user_conns["connected"]),
        "rejected": len(user_conns["rejected"]),
    }

    return {
        "handler": "get_status_summary",
        "document_id": str(doc_id) if doc_id else None,
        "total_workflows": total,
        "status_counts": counts,
        "in_app_connections": in_app_summary,
        "total_connected": counts.get("ALREADY_CONNECTED", 0) + in_app_summary["connected"],
    }


async def handle_generate_excel_report(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    doc_id = _parse_optional_uuid(arguments.get("document_id"))
    if doc_id is None:
        doc = (
            await session.execute(
                select(UploadedDocument)
                .where(UploadedDocument.user_id == user_id)
                .order_by(UploadedDocument.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    else:
        doc = (
            await session.execute(
                select(UploadedDocument).where(
                    UploadedDocument.id == doc_id,
                    UploadedDocument.user_id == user_id,
                )
            )
        ).scalar_one_or_none()

    if doc is None:
        return {
            "handler": "generate_excel_report",
            "error": "No uploaded placement document found yet. Upload a PDF or Excel file first.",
        }

    latest_ver = (
        await session.execute(
            select(func.coalesce(func.max(ExcelReport.report_version), 0)).where(
                ExcelReport.document_id == doc.id,
                ExcelReport.user_id == user_id,
            )
        )
    ).scalar_one()
    next_version = int(latest_ver) + 1

    rows = await _gather_report_rows(session, user_id=user_id, document_id=doc.id)
    xlsx_bytes, summary_counts = build_excel_report_bytes(
        document_filename=doc.original_filename,
        original_headers=list(doc.original_headers or []),
        rows=rows,
        rule_snapshot={"college_first": True, "generated_via": "agent_approved"},
        report_version=next_version,
    )

    storage = SupabaseStorageProvider(settings)
    storage_path = storage.build_report_path(user_id, doc.id, next_version)
    filename = f"rvce_report_{doc.id.hex[:8]}_v{next_version}.xlsx"
    storage.upload_bytes(
        bucket=settings.supabase_reports_bucket,
        path=storage_path,
        data=xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    signed_url = storage.create_signed_download_url(bucket=settings.supabase_reports_bucket, path=storage_path)

    report = ExcelReport(
        user_id=user_id,
        document_id=doc.id,
        storage_bucket=settings.supabase_reports_bucket,
        storage_path=storage_path,
        filename=filename,
        total_students=len(rows),
        summary_counts=summary_counts,
        report_version=next_version,
    )
    session.add(report)
    await session.flush()

    return {
        "handler": "generate_excel_report",
        "report_id": str(report.id),
        "filename": filename,
        "report_version": next_version,
        "total_students": len(rows),
        "summary_counts": summary_counts,
        "download_url": signed_url,
    }


async def handle_search_students(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    """AI tool handler for student search using indexed PostgreSQL lookup."""
    query = str(arguments.get("query") or "").strip()
    limit = int(arguments.get("limit") or 10)
    res = await search_students(session, user_id=user_id, query=query, limit=limit)
    return {"handler": "search_students", **res}


async def handle_send_connection_request(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    """Safe connection-request handler invoked ONLY after human approval.

    Strictly enforces:
    1) Priority-1 mandatory college match (blocks COLLEGE_MISMATCH / COLLEGE_UNVERIFIED).
    2) Scenario 1 ALREADY_CONNECTED check (stops duplicate outreach).
    3) Cross-document duplicate workflow protection.
    4) Never scrapes LinkedIn or fakes REQUEST_SENT — prepares REQUEST_PENDING for user confirmation.
    """
    match_id = _parse_optional_uuid(arguments.get("match_id"))
    student_name = str(arguments.get("student_name") or "").strip()
    existing_status = str(arguments.get("existing_connection_status") or "STATUS_UNVERIFIED")
    message_draft = str(arguments.get("message_draft") or "").strip() or None

    match: StudentProfileMatch | None = None
    if match_id is not None:
        match = (
            await session.execute(
                select(StudentProfileMatch).where(
                    StudentProfileMatch.id == match_id,
                    StudentProfileMatch.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
    elif student_name:
        search_res = await search_students(session, user_id=user_id, query=student_name, limit=5)
        matched_rows = [r for r in search_res["results"] if r.get("match_id")]
        registered_rows = [r for r in search_res["results"] if r.get("source") == "registered_user"]
        if len(matched_rows) == 0:
            other_users = [r for r in registered_rows if not r.get("is_self")]
            if len(other_users) == 1:
                target_user = other_users[0]
                recipient_id = _parse_optional_uuid(target_user.get("profile_id"))
                if recipient_id is not None:
                    try:
                        res = await send_user_connection_request(
                            session,
                            requester_id=user_id,
                            recipient_id=recipient_id,
                            message=message_draft,
                        )
                        return {
                            "handler": "send_connection_request",
                            "connection_id": res["connection_id"],
                            "status": res["outcome_status"],
                            "college_match_status": res["college_match_status"],
                            "recipient_name": res["recipient_name"],
                            "recipient_email": res["recipient_email"],
                            "profile_url": res.get("profile_url"),
                            "reason": res["reason"],
                            "_notification_event": res.get("_notification_event"),
                        }
                    except Exception as exc:  # noqa: BLE001
                        return {
                            "handler": "send_connection_request",
                            "status": "COLLEGE_MISMATCH" if "COLLEGE_MISMATCH" in str(getattr(exc, "code", "")) else "SKIPPED",
                            "reason": str(exc),
                        }
            if len(other_users) > 1:
                return {
                    "handler": "send_connection_request",
                    "status": "MANUAL_REVIEW_REQUIRED",
                    "reason": (
                        f"Multiple registered users matched '{student_name}'. "
                        "Please open /search and click Connect on the exact person."
                    ),
                    "candidates": other_users,
                }
            if registered_rows and all(r.get("is_self") for r in registered_rows):
                return {
                    "handler": "send_connection_request",
                    "status": "SKIPPED",
                    "reason": f"'{student_name}' matches your own account — you cannot send a connection request to yourself.",
                }
            return {
                "handler": "send_connection_request",
                "status": "USER_NOT_FOUND",
                "reason": f"No matched candidate profile or registered user found for '{student_name}'.",
            }
        # Refuse to guess when multiple distinct students share the same name!
        if len(matched_rows) > 1:
            return {
                "handler": "send_connection_request",
                "status": "MANUAL_REVIEW_REQUIRED",
                "reason": f"Multiple candidates matched '{student_name}'. Please pick the exact student on /search or pass match_id.",
                "candidates": matched_rows,
            }
        found_mid = _parse_optional_uuid(matched_rows[0]["match_id"])
        if found_mid is not None:
            match = (
                await session.execute(
                    select(StudentProfileMatch).where(
                        StudentProfileMatch.id == found_mid,
                        StudentProfileMatch.user_id == user_id,
                    )
                )
            ).scalar_one_or_none()
    else:
        return {
            "handler": "send_connection_request",
            "status": "MANUAL_REVIEW_REQUIRED",
            "reason": "Provide either student_name or match_id.",
        }

    if match is None:
        return {
            "handler": "send_connection_request",
            "status": "USER_NOT_FOUND",
            "reason": "Candidate match record was not found for this user.",
        }

    # Idempotency check
    idem_key = f"match-{match.id}"
    existing_req = (
        await session.execute(
            select(ConnectionRequest).where(
                ConnectionRequest.user_id == user_id,
                ConnectionRequest.idempotency_key == idem_key,
            )
        )
    ).scalar_one_or_none()

    lp: LinkedInProfile | None = None
    if match.linkedin_profile_id:
        lp = (
            await session.execute(select(LinkedInProfile).where(LinkedInProfile.id == match.linkedin_profile_id))
        ).scalar_one_or_none()

    if existing_req is not None:
        return {
            "handler": "send_connection_request",
            "connection_id": str(existing_req.id),
            "status": existing_req.connection_status,
            "profile_url": lp.profile_url if lp else None,
            "reason": f"Workflow already exists with status '{existing_req.connection_status}' (no duplicate created).",
        }

    # Strict college-first + Scenario 1 checks
    if match.college_match_status != "MATCHED":
        final_status = (
            match.college_match_status
            if match.college_match_status in ("COLLEGE_MISMATCH", "COLLEGE_UNVERIFIED")
            else "MANUAL_REVIEW_REQUIRED"
        )
        action_mode = "none"
        reason = match.decision_reason or "Blocked: mandatory Priority-1 college match did not pass."
    elif existing_status == "CONNECTED":
        final_status = "ALREADY_CONNECTED"
        action_mode = "none"
        reason = "User already connected; no duplicate request created."
    elif match.matching_decision != "ELIGIBLE":
        final_status = match.matching_decision if match.matching_decision in ALL_CONNECTION_STATUSES else "SKIPPED"
        action_mode = "none"
        reason = match.decision_reason or "Validation condition failed."
    else:
        final_status = "REQUEST_PENDING"
        action_mode = "human_in_the_loop"
        reason = (
            "Safe mode: request prepared as REQUEST_PENDING. Open the LinkedIn profile link to send "
            "manually, then click Confirm Sent (unauthorized auto-clicking is disabled)."
        )

    conn_req = ConnectionRequest(
        user_id=user_id,
        student_id=match.student_id,
        match_id=match.id,
        linkedin_profile_id=match.linkedin_profile_id,
        processing_job_id=match.processing_job_id,
        idempotency_key=idem_key,
        existing_connection_status=existing_status,
        connection_status=final_status,
        action_mode=action_mode,
        message_draft=message_draft,
        confirmed_by_user=existing_status == "CONNECTED",
        confirmed_at=datetime.now(tz=UTC) if existing_status == "CONNECTED" else None,
        skip_or_failure_reason=reason if final_status != "REQUEST_PENDING" else None,
        evidence={"initiated_via": "agent_approved_tool"},
    )
    session.add(conn_req)
    await session.flush()

    session.add(
        ConnectionStatusHistory(
            user_id=user_id,
            connection_request_id=conn_req.id,
            previous_status=None,
            new_status=final_status,
            reason=reason,
            actor_type="agent",
            actor_id=user_id,
        )
    )
    await session.flush()

    return {
        "handler": "send_connection_request",
        "connection_id": str(conn_req.id),
        "status": final_status,
        "action_mode": action_mode,
        "profile_url": lp.profile_url if lp else None,
        "message_draft": message_draft,
        "reason": reason,
    }


async def handle_update_profile(
    *,
    session: AsyncSession,
    user_id: UUID,
    arguments: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    """Safely update ONLY user-specified profile fields after human approval.

    Validates input through `ProfileUpdateRequest` and reuses `ProfileService.update_profile`,
    so `email`, `role`, and untouched fields can never be overwritten.
    """
    try:
        payload = ProfileUpdateRequest(**arguments)
    except ValidationError as exc:
        return {
            "handler": "update_profile",
            "status": "INVALID_ARGUMENTS",
            "error": str(exc.errors()[0]["msg"]) if exc.errors() else "Invalid profile fields.",
        }

    changed = payload.model_dump(exclude_unset=True)
    if not changed:
        return {
            "handler": "update_profile",
            "status": "SKIPPED",
            "error": "No editable profile fields were provided (full_name, college_name, department, graduation_year, or linkedin_profile_url).",
        }

    service = ProfileService(session)
    updated_profile = await service.update_profile(user_id, payload)
    response = await service.to_profile_response(updated_profile)

    return {
        "handler": "update_profile",
        "status": "UPDATED",
        "updated_fields": sorted(changed.keys()),
        "profile": {
            "full_name": response.full_name,
            "college_name": response.college_name,
            "department": response.department,
            "graduation_year": response.graduation_year,
            "linkedin_profile_url": response.linkedin_profile_url,
        },
        "reason": f"Updated profile field(s): {', '.join(sorted(changed.keys()))}.",
    }


DOMAIN_HANDLERS = {
    "list_documents": handle_list_documents,
    "list_college_matched_students": handle_list_college_matched_students,
    "list_already_connected": handle_list_already_connected,
    "get_status_summary": handle_get_status_summary,
    "generate_excel_report": handle_generate_excel_report,
    "search_students": handle_search_students,
    "send_connection_request": handle_send_connection_request,
    "update_profile": handle_update_profile,
}
