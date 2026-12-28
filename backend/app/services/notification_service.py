"""Persistent notification creation + real-time WebSocket push service."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.notification import Notification
from app.services.realtime_manager import realtime_manager


def serialize_notification(n: Notification) -> dict[str, Any]:
    return {
        "id": str(n.id),
        "user_id": str(n.user_id),
        "actor_id": str(n.actor_id) if n.actor_id else None,
        "type": n.type,
        "title": n.title,
        "body": n.body,
        "reference_id": str(n.reference_id) if n.reference_id else None,
        "link_path": n.link_path,
        "is_read": n.is_read,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


async def create_notification(
    session: AsyncSession,
    *,
    recipient_id: UUID,
    actor_id: UUID | None,
    notif_type: str,
    title: str,
    body: str,
    reference_id: UUID | None = None,
    link_path: str | None = "/connections",
) -> dict[str, Any]:
    """Insert a persisted notification row and return its serialized payload.

    Caller should call `push_notification_event(payload)` AFTER `session.commit()`
    so clients never receive an event for a rolled-back transaction.
    """
    row = Notification(
        user_id=recipient_id,
        actor_id=actor_id,
        type=notif_type,
        title=title.strip()[:160],
        body=body.strip()[:500],
        reference_id=reference_id,
        link_path=link_path,
        is_read=False,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return serialize_notification(row)


async def push_notification_event(notification_payload: dict[str, Any]) -> None:
    """Best-effort live WebSocket push (safe even when recipient is offline)."""
    recipient_id = UUID(notification_payload["user_id"])
    await realtime_manager.send_to_user(
        recipient_id,
        {"type": "notification.created", "notification": notification_payload},
    )


async def list_my_notifications(
    session: AsyncSession,
    *,
    user_id: UUID,
    limit: int = 30,
) -> dict[str, Any]:
    bounded = max(1, min(100, limit))
    rows = (
        await session.execute(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .limit(bounded)
        )
    ).scalars().all()
    unread = (
        await session.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
    ).scalar_one()
    return {
        "unread_count": int(unread),
        "items": [serialize_notification(n) for n in rows],
    }


async def mark_notification_read(
    session: AsyncSession,
    *,
    user_id: UUID,
    notification_id: UUID,
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(Notification).where(Notification.id == notification_id, Notification.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Notification not found.", code="NOTIFICATION_NOT_FOUND")
    if not row.is_read:
        row.is_read = True
        row.read_at = datetime.now(tz=UTC)
        await session.flush()
    return serialize_notification(row)


async def mark_all_notifications_read(
    session: AsyncSession,
    *,
    user_id: UUID,
) -> int:
    result = await session.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(tz=UTC))
    )
    return int(result.rowcount or 0)
