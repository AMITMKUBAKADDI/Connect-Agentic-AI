"""Business logic for canonical college master and alias creation."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.audit import AuditLog
from app.db.models.college import College, CollegeAlias
from app.repositories.audit_repo import AuditRepository
from app.repositories.college_repo import CollegeRepository
from app.schemas.college import CollegeAliasCreateRequest, CollegeCreateRequest
from app.services.normalization_service import normalize_college_name


class CollegeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = CollegeRepository(session)
        self.audits = AuditRepository(session)

    async def list_colleges(
        self, *, search: str | None = None, limit: int = 20, offset: int = 0
    ) -> tuple[list[College], int]:
        return await self.repo.list_colleges(search=search, limit=limit, offset=offset)

    async def create_college(
        self, actor_id: UUID, payload: CollegeCreateRequest, *, request_id: str | None = None
    ) -> College:
        normalized = normalize_college_name(payload.canonical_name)
        if not normalized:
            raise ConflictError("College name cannot be empty after normalization.", code="INVALID_COLLEGE_NAME")

        existing = await self.repo.get_by_normalized_name(normalized)
        if existing is not None:
            raise ConflictError(
                f"College '{existing.canonical_name}' already exists.",
                code="COLLEGE_ALREADY_EXISTS",
                details={"college_id": str(existing.id)},
            )

        college = College(
            canonical_name=payload.canonical_name.strip(),
            normalized_name=normalized,
            short_code=payload.short_code.strip() if payload.short_code else None,
            city=payload.city.strip() if payload.city else None,
            state=payload.state.strip() if payload.state else None,
            country=payload.country.strip(),
        )
        await self.repo.create_college(college)
        await self.audits.record(
            AuditLog(
                user_id=actor_id,
                actor_type="user",
                action="college.create",
                resource_type="college",
                resource_id=str(college.id),
                request_id=request_id,
                outcome="success",
                details={"canonical_name": college.canonical_name},
            )
        )
        await self.session.commit()
        refreshed = await self.repo.get_by_id(college.id)
        assert refreshed is not None
        return refreshed

    async def add_alias(
        self,
        actor_id: UUID,
        college_id: UUID,
        payload: CollegeAliasCreateRequest,
        *,
        request_id: str | None = None,
    ) -> CollegeAlias:
        college = await self.repo.get_by_id(college_id)
        if college is None:
            raise NotFoundError("College not found.", code="COLLEGE_NOT_FOUND")

        normalized = normalize_college_name(payload.alias_name)
        if not normalized:
            raise ConflictError("Alias name cannot be empty after normalization.", code="INVALID_ALIAS_NAME")

        existing = await self.repo.get_alias_by_normalized(normalized)
        if existing is not None:
            raise ConflictError(
                "This alias is already registered.",
                code="ALIAS_ALREADY_EXISTS",
                details={"college_id": str(existing.college_id)},
            )

        alias = CollegeAlias(
            college_id=college.id,
            alias_name=payload.alias_name.strip(),
            normalized_alias=normalized,
            source=payload.source,
        )
        await self.repo.create_alias(alias)
        await self.audits.record(
            AuditLog(
                user_id=actor_id,
                actor_type="user",
                action="college_alias.create",
                resource_type="college_alias",
                resource_id=str(alias.id),
                request_id=request_id,
                outcome="success",
                details={"college_id": str(college.id), "alias_name": alias.alias_name},
            )
        )
        await self.session.commit()
        await self.session.refresh(alias)
        return alias
