"""Business logic for profile updates and configurable mutual-connection rules."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.audit import AuditLog
from app.db.models.college import College
from app.db.models.profile import Profile, UserNetworkingSettings
from app.repositories.audit_repo import AuditRepository
from app.repositories.college_repo import CollegeRepository
from app.repositories.profile_repo import ProfileRepository
from app.schemas.profile import NetworkingSettingsUpdateRequest, ProfileResponse, ProfileUpdateRequest
from app.services.normalization_service import normalize_college_name


class ProfileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.profiles = ProfileRepository(session)
        self.colleges = CollegeRepository(session)
        self.audits = AuditRepository(session)

    async def get_profile(self, user_id: UUID) -> Profile:
        profile = await self.profiles.get_by_id(user_id)
        if profile is None:
            raise NotFoundError("Profile not initialized for authenticated user.", code="PROFILE_NOT_INITIALIZED")
        return profile

    async def to_profile_response(self, profile: Profile) -> ProfileResponse:
        college_name: str | None = None
        if profile.college_id is not None:
            college = await self.colleges.get_by_id(profile.college_id)
            if college is not None:
                college_name = college.canonical_name
        data = ProfileResponse.model_validate(profile).model_dump()
        data["college_name"] = college_name
        return ProfileResponse(**data)

    async def update_profile(
        self, user_id: UUID, payload: ProfileUpdateRequest, *, request_id: str | None = None
    ) -> Profile:
        profile = await self.get_profile(user_id)
        updates = payload.model_dump(exclude_unset=True)
        college_name_input = updates.pop("college_name", None)

        if college_name_input is not None:
            trimmed = college_name_input.strip()
            if not trimmed:
                updates["college_id"] = None
            else:
                norm = normalize_college_name(trimmed)
                existing_college = await self.colleges.get_by_normalized_name(norm)
                if existing_college is not None:
                    updates["college_id"] = existing_college.id
                else:
                    existing_alias = await self.colleges.get_alias_by_normalized(norm)
                    if existing_alias is not None:
                        updates["college_id"] = existing_alias.college_id
                    else:
                        new_college = College(canonical_name=trimmed, normalized_name=norm)
                        await self.colleges.create_college(new_college)
                        updates["college_id"] = new_college.id

        if "college_id" in updates and updates["college_id"] is not None:
            college = await self.colleges.get_by_id(updates["college_id"])
            if college is None:
                raise NotFoundError("Selected college does not exist.", code="COLLEGE_NOT_FOUND")

        for field, value in updates.items():
            setattr(profile, field, value)

        await self.audits.record(
            AuditLog(
                user_id=user_id,
                actor_type="user",
                action="profile.update",
                resource_type="profile",
                resource_id=str(user_id),
                request_id=request_id,
                outcome="success",
                details={"updated_fields": sorted(updates.keys())},
            )
        )
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def get_settings(self, user_id: UUID) -> UserNetworkingSettings:
        settings = await self.profiles.get_settings(user_id)
        if settings is None:
            # Ensure profile exists before creating settings
            await self.get_profile(user_id)
            settings = await self.profiles.create_settings(user_id)
            await self.session.commit()
            await self.session.refresh(settings)
        return settings

    async def update_settings(
        self,
        user_id: UUID,
        payload: NetworkingSettingsUpdateRequest,
        *,
        request_id: str | None = None,
    ) -> UserNetworkingSettings:
        settings = await self.get_settings(user_id)
        updates = payload.model_dump(exclude_unset=True)

        next_rule = updates.get("mutual_rule_type", settings.mutual_rule_type)
        next_min = updates.get("min_mutual_connections", settings.min_mutual_connections)
        if next_rule == "MINIMUM_COUNT" and (next_min is None or next_min < 1):
            raise ValueError("min_mutual_connections must be >= 1 when mutual_rule_type is MINIMUM_COUNT.")

        for field, value in updates.items():
            setattr(settings, field, value)

        await self.audits.record(
            AuditLog(
                user_id=user_id,
                actor_type="user",
                action="settings.update",
                resource_type="user_networking_settings",
                resource_id=str(user_id),
                request_id=request_id,
                outcome="success",
                details={"updated_fields": sorted(updates.keys())},
            )
        )
        await self.session.commit()
        await self.session.refresh(settings)
        return settings
