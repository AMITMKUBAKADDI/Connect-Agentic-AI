"""Repository for user profile and networking settings (strictly scoped to user_id)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.profile import Profile, UserNetworkingSettings


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UUID) -> Profile | None:
        stmt = select(Profile).where(Profile.id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_settings(self, user_id: UUID) -> UserNetworkingSettings | None:
        stmt = select(UserNetworkingSettings).where(UserNetworkingSettings.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_settings(self, user_id: UUID) -> UserNetworkingSettings:
        settings = UserNetworkingSettings(user_id=user_id)
        self.session.add(settings)
        await self.session.flush()
        return settings
