"""REST routes for in-app connections between registered users."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id
from app.services.notification_service import push_notification_event
from app.services.user_connection_service import (
    list_my_user_connections,
    respond_to_user_connection,
    send_user_connection_request,
)

router = APIRouter(prefix="/user-connections", tags=["In-App User Connections"])


class SendUserConnectionRequest(BaseModel):
    recipient_id: UUID
    message: str | None = Field(default=None, max_length=1000)


class RespondUserConnectionRequest(BaseModel):
    decision: Literal["ACCEPTED", "REJECTED"]


@router.get("", response_model=dict)
async def get_my_user_connections(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    """List incoming, outgoing, accepted, and rejected in-app connections."""
    return await list_my_user_connections(session, user_id=user_id)


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_user_connection(
    payload: SendUserConnectionRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    """Send an in-app connection request to another registered user."""
    result = await send_user_connection_request(
        session,
        requester_id=user_id,
        recipient_id=payload.recipient_id,
        message=payload.message,
    )
    await session.commit()
    notif_event = result.pop("_notification_event", None)
    if notif_event is not None:
        await push_notification_event(notif_event)
    return result


@router.post("/{connection_id}/respond", response_model=dict)
async def respond_user_connection(
    connection_id: UUID,
    payload: RespondUserConnectionRequest,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> dict:
    """Accept or decline a pending incoming in-app connection request."""
    result = await respond_to_user_connection(
        session,
        user_id=user_id,
        connection_id=connection_id,
        decision=payload.decision,
    )
    await session.commit()
    notif_event = result.pop("_notification_event", None)
    if notif_event is not None:
        await push_notification_event(notif_event)
    return result
