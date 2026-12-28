"""FastAPI shared dependencies: DB session, verified JWT user, and role checks."""

from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, ForbiddenError
from app.core.security import AuthenticatedClaims, verify_supabase_jwt
from app.db.models.profile import Profile
from app.db.session import get_session_factory
from app.repositories.profile_repo import ProfileRepository

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedClaims:
    """Strictly verify the Supabase JWT and extract authenticated claims."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authorization Bearer token is required.", code="MISSING_TOKEN")
    return verify_supabase_jwt(credentials.credentials, settings)


async def get_current_user_id(
    claims: Annotated[AuthenticatedClaims, Depends(get_current_claims)],
) -> UUID:
    """Return ONLY the verified JWT subject UUID — never trust body-supplied user_id."""
    return claims.user_id


async def get_authenticated_db(
    _user_id: Annotated[UUID, Depends(get_current_user_id)],
) -> AsyncIterator[AsyncSession]:
    """Open a DB session ONLY after JWT authentication has succeeded."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session


async def get_current_profile(
    user_id: Annotated[UUID, Depends(get_current_user_id)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> Profile:
    profile = await ProfileRepository(session).get_by_id(user_id)
    if profile is None:
        raise ForbiddenError(
            "User profile is not initialized in the database yet.",
            code="PROFILE_NOT_INITIALIZED",
        )
    if not profile.is_active:
        raise ForbiddenError("User account is deactivated.", code="ACCOUNT_DISABLED")
    return profile


async def require_admin(
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> Profile:
    if profile.role != "admin":
        raise ForbiddenError("Administrator privileges are required.", code="ADMIN_REQUIRED")
    return profile


def get_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)
