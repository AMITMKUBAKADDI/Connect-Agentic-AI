"""Canonical college master and alias endpoints (supports manual creation)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_db, get_current_profile, get_current_user_id, get_request_id
from app.db.models.profile import Profile
from app.schemas.college import (
    CollegeAliasCreateRequest,
    CollegeAliasResponse,
    CollegeCreateRequest,
    CollegeResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.college_service import CollegeService

router = APIRouter(prefix="/colleges", tags=["Colleges & Aliases"])


@router.get("", response_model=PaginatedResponse[CollegeResponse])
async def list_colleges(
    _user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[CollegeResponse]:
    rows, total = await CollegeService(session).list_colleges(search=q, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[CollegeResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=CollegeResponse, status_code=status.HTTP_201_CREATED)
async def create_college(
    payload: CollegeCreateRequest,
    request: Request,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> CollegeResponse:
    college = await CollegeService(session).create_college(
        profile.id, payload, request_id=get_request_id(request)
    )
    return CollegeResponse.model_validate(college)


@router.post("/{college_id}/aliases", response_model=CollegeAliasResponse, status_code=status.HTTP_201_CREATED)
async def create_college_alias(
    college_id: UUID,
    payload: CollegeAliasCreateRequest,
    request: Request,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> CollegeAliasResponse:
    alias = await CollegeService(session).add_alias(
        profile.id, college_id, payload, request_id=get_request_id(request)
    )
    return CollegeAliasResponse.model_validate(alias)
