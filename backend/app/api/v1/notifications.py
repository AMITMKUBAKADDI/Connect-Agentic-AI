"""REST notification routes, online presence endpoint, and authenticated WebSocket stream."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import verify_supabase_jwt
from app.services.notification_service import (
    list_my_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from app.services.realtime_manager import realtime_manager

router = APIRouter(prefix="/notifications", tags=["Notifications & Realtime"])
ws_router = APIRouter(tags=["Notifications & Realtime"])


@router.get("", response_model=dict)
async def get_notifications(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    limit: int = Query(default=30, ge=1, le=100),
) -> dict:
    """List the authenticated user's persisted notifications and unread count."""
    return await list_my_notifications(session, user_id=user_id, limit=limit)


@router.post("/{notification_id}/read", response_model=dict)
async def read_one_notification(
    notification_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    item = await mark_notification_read(session, user_id=user_id, notification_id=notification_id)
    await session.commit()
    return item


@router.post("/read-all", response_model=dict)
async def read_all_notifications(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    updated = await mark_all_notifications_read(session, user_id=user_id)
    await session.commit()
    return {"marked_read": updated}


@ws_router.get("/presence", response_model=dict)
async def get_online_presence(
    _user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> dict:
    """Return IDs of currently online users connected via WebSocket."""
    return {"online_user_ids": realtime_manager.online_user_ids()}


@ws_router.websocket("/ws")
async def realtime_websocket(
    websocket: WebSocket,
    token: str = Query(default="", description="Supabase access JWT"),
) -> None:
    """Authenticated WebSocket for live connection notifications & online presence.

    Free-tier friendly:
    - Authenticates JWT BEFORE accepting the socket (closes 1008 if invalid).
    - Responds to client `ping` heartbeat with `pong` so Render proxies keep it alive.
    - Broadcasts `presence.update` on connect and disconnect.
    """
    settings = get_settings()
    if not token:
        await websocket.close(code=1008, reason="Missing authentication token.")
        return

    try:
        claims = verify_supabase_jwt(token, settings)
        user_id = claims.user_id
    except (AuthenticationError, ValueError):
        await websocket.close(code=1008, reason="Invalid or expired token.")
        return

    await realtime_manager.connect(user_id, websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await realtime_manager.disconnect(user_id, websocket)
