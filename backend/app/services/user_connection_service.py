"""Service logic for in-app connections between registered users (`public.user_connections`)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.db.models.college import College
from app.db.models.profile import Profile
from app.db.models.user_connection import UserConnection
from app.services.notification_service import create_notification


def compute_pair_college_status(requester: Profile, recipient: Profile) -> str:
    """Apply college-first rule honestly without ever faking a verified match."""
    if requester.college_id is None or recipient.college_id is None:
        return "COLLEGE_UNVERIFIED"
    if requester.college_id == recipient.college_id:
        return "MATCHED"
    return "COLLEGE_MISMATCH"


async def _find_pair(
    session: AsyncSession, user_a: UUID, user_b: UUID
) -> UserConnection | None:
    return (
        await session.execute(
            select(UserConnection).where(
                or_(
                    and_(UserConnection.requester_id == user_a, UserConnection.recipient_id == user_b),
                    and_(UserConnection.requester_id == user_b, UserConnection.recipient_id == user_a),
                )
            )
        )
    ).scalar_one_or_none()


async def send_user_connection_request(
    session: AsyncSession,
    *,
    requester_id: UUID,
    recipient_id: UUID,
    message: str | None = None,
) -> dict[str, Any]:
    """Create a symmetric, idempotent in-app connection request between two registered users."""
    if requester_id == recipient_id:
        raise AppError("You cannot send a connection request to yourself.", status_code=400, code="SELF_CONNECTION_NOT_ALLOWED")

    requester = (await session.execute(select(Profile).where(Profile.id == requester_id))).scalar_one_or_none()
    recipient = (
        await session.execute(select(Profile).where(Profile.id == recipient_id, Profile.is_active.is_(True)))
    ).scalar_one_or_none()
    if requester is None or recipient is None:
        raise NotFoundError("Target registered user was not found.", code="USER_NOT_FOUND")

    existing = await _find_pair(session, requester_id, recipient_id)
    if existing is not None:
        direction = "outgoing" if existing.requester_id == requester_id else "incoming"
        outcome_label = {
            "ACCEPTED": "ALREADY_CONNECTED",
            "PENDING": "REQUEST_PENDING",
            "REJECTED": "SKIPPED",
        }.get(existing.status, existing.status)
        return {
            "connection_id": str(existing.id),
            "status": existing.status,
            "outcome_status": outcome_label,
            "direction": direction,
            "college_match_status": existing.college_match_status,
            "recipient_name": (recipient.full_name or "").strip() or recipient.email.split("@")[0],
            "recipient_email": recipient.email,
            "created": False,
            "reason": (
                f"A connection already exists with status '{existing.status}' ({direction}). No duplicate created."
            ),
        }

    college_status = compute_pair_college_status(requester, recipient)
    if college_status == "COLLEGE_MISMATCH":
        raise ConflictError(
            "Blocked: your college does not match this user's college (mandatory Priority-1 college check).",
            code="COLLEGE_MISMATCH",
            details={"college_match_status": college_status},
        )

    cleaned_msg = message.strip()[:1000] if message and message.strip() else None
    conn = UserConnection(
        requester_id=requester_id,
        recipient_id=recipient_id,
        status="PENDING",
        college_match_status=college_status,
        message=cleaned_msg,
    )
    session.add(conn)
    await session.flush()

    sender_name = (requester.full_name or "").strip() or requester.email.split("@")[0]
    notif_event = await create_notification(
        session,
        recipient_id=recipient_id,
        actor_id=requester_id,
        notif_type="CONNECTION_REQUEST",
        title="New connection request",
        body=f"{sender_name} sent you a connection request.",
        reference_id=conn.id,
        link_path="/connections",
    )

    note = (
        "Connection request sent and verified by college match."
        if college_status == "MATCHED"
        else "Connection request sent as PENDING (marked COLLEGE_UNVERIFIED because one or both profiles have not added a college yet)."
    )
    return {
        "connection_id": str(conn.id),
        "status": conn.status,
        "outcome_status": "REQUEST_PENDING",
        "direction": "outgoing",
        "college_match_status": college_status,
        "recipient_name": (recipient.full_name or "").strip() or recipient.email.split("@")[0],
        "recipient_email": recipient.email,
        "profile_url": recipient.linkedin_profile_url,
        "created": True,
        "reason": note,
        "_notification_event": notif_event,
    }


async def respond_to_user_connection(
    session: AsyncSession,
    *,
    user_id: UUID,
    connection_id: UUID,
    decision: str,
) -> dict[str, Any]:
    """Allow the recipient to accept or reject a PENDING in-app connection request."""
    if decision not in ("ACCEPTED", "REJECTED"):
        raise AppError("Decision must be 'ACCEPTED' or 'REJECTED'.", status_code=400, code="INVALID_DECISION")

    conn = (
        await session.execute(select(UserConnection).where(UserConnection.id == connection_id))
    ).scalar_one_or_none()
    if conn is None:
        raise NotFoundError("Connection request not found.", code="CONNECTION_NOT_FOUND")
    if conn.recipient_id != user_id:
        raise ForbiddenError("Only the recipient can accept or decline this request.", code="NOT_RECIPIENT")
    if conn.status != "PENDING":
        raise ConflictError(f"Request already resolved with status '{conn.status}'.", code="ALREADY_RESOLVED")

    conn.status = decision
    conn.responded_at = datetime.now(tz=UTC)
    await session.flush()

    responder = (await session.execute(select(Profile).where(Profile.id == user_id))).scalar_one_or_none()
    responder_name = (
        ((responder.full_name or "").strip() or responder.email.split("@")[0]) if responder else "A user"
    )
    is_accepted = decision == "ACCEPTED"
    notif_event = await create_notification(
        session,
        recipient_id=conn.requester_id,
        actor_id=user_id,
        notif_type="CONNECTION_ACCEPTED" if is_accepted else "CONNECTION_REJECTED",
        title="Connection accepted" if is_accepted else "Connection request declined",
        body=(
            f"{responder_name} accepted your connection request."
            if is_accepted
            else f"{responder_name} declined your connection request."
        ),
        reference_id=conn.id,
        link_path="/connections",
    )

    return {
        "connection_id": str(conn.id),
        "status": conn.status,
        "college_match_status": conn.college_match_status,
        "responded_at": conn.responded_at.isoformat() if conn.responded_at else None,
        "_notification_event": notif_event,
    }


async def list_my_user_connections(
    session: AsyncSession,
    *,
    user_id: UUID,
) -> dict[str, Any]:
    """Return grouped incoming, outgoing, connected, and rejected in-app connections."""
    rows = (
        await session.execute(
            select(UserConnection)
            .where(or_(UserConnection.requester_id == user_id, UserConnection.recipient_id == user_id))
            .order_by(UserConnection.updated_at.desc())
        )
    ).scalars().all()

    peer_ids = {r.recipient_id if r.requester_id == user_id else r.requester_id for r in rows}
    peers: dict[UUID, Profile] = {}
    colleges: dict[UUID, str] = {}
    if peer_ids:
        p_rows = (await session.execute(select(Profile).where(Profile.id.in_(peer_ids)))).scalars().all()
        peers = {p.id: p for p in p_rows}
        c_ids = {p.college_id for p in p_rows if p.college_id is not None}
        if c_ids:
            c_rows = (await session.execute(select(College).where(College.id.in_(c_ids)))).scalars().all()
            colleges = {c.id: c.canonical_name for c in c_rows}

    incoming: list[dict[str, Any]] = []
    outgoing: list[dict[str, Any]] = []
    connected: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for r in rows:
        is_outgoing = r.requester_id == user_id
        peer_id = r.recipient_id if is_outgoing else r.requester_id
        peer = peers.get(peer_id)
        item = {
            "id": str(r.id),
            "peer_id": str(peer_id),
            "peer_name": ((peer.full_name or "").strip() or peer.email.split("@")[0]) if peer else "Unknown user",
            "peer_email": peer.email if peer else None,
            "peer_college": colleges.get(peer.college_id) if (peer and peer.college_id) else None,
            "peer_department": peer.department if peer else None,
            "peer_graduation_year": peer.graduation_year if peer else None,
            "peer_linkedin_url": peer.linkedin_profile_url if peer else None,
            "direction": "outgoing" if is_outgoing else "incoming",
            "status": r.status,
            "college_match_status": r.college_match_status,
            "message": r.message,
            "responded_at": r.responded_at.isoformat() if r.responded_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        if r.status == "ACCEPTED":
            connected.append(item)
        elif r.status == "REJECTED":
            rejected.append(item)
        elif is_outgoing:
            outgoing.append(item)
        else:
            incoming.append(item)

    return {
        "incoming": incoming,
        "outgoing": outgoing,
        "connected": connected,
        "rejected": rejected,
    }
