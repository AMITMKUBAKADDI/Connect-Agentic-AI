"""Authenticated user profile and configurable mutual-connection settings routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_user_id, get_request_id
from app.schemas.profile import (
    NetworkingSettingsResponse,
    NetworkingSettingsUpdateRequest,
    ProfileResponse,
    ProfileUpdateRequest,
)
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/me", tags=["Profile & Settings"])


@router.get("", response_model=ProfileResponse)
async def get_my_profile(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ProfileResponse:
    service = ProfileService(session)
    profile = await service.get_profile(user_id)
    return await service.to_profile_response(profile)


@router.patch("", response_model=ProfileResponse)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ProfileResponse:
    service = ProfileService(session)
    profile = await service.update_profile(
        user_id, payload, request_id=get_request_id(request)
    )
    return await service.to_profile_response(profile)


@router.get("/settings", response_model=NetworkingSettingsResponse)
async def get_my_networking_settings(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> NetworkingSettingsResponse:
    settings = await ProfileService(session).get_settings(user_id)
    return NetworkingSettingsResponse.model_validate(settings)


@router.patch("/settings", response_model=NetworkingSettingsResponse)
async def update_my_networking_settings(
    payload: NetworkingSettingsUpdateRequest,
    request: Request,
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> NetworkingSettingsResponse:
    settings = await ProfileService(session).update_settings(
        user_id, payload, request_id=get_request_id(request)
    )
    return NetworkingSettingsResponse.model_validate(settings)
