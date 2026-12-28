"""Repository for canonical colleges and approved alias mappings."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.college import College, CollegeAlias


class CollegeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_colleges(
        self, *, search: str | None = None, limit: int = 20, offset: int = 0
    ) -> tuple[list[College], int]:
        filters = [College.is_active.is_(True)]
        if search:
            pattern = f"%{search.lower().strip()}%"
            alias_subq = (
                select(CollegeAlias.college_id)
                .where(CollegeAlias.is_active.is_(True), CollegeAlias.normalized_alias.like(pattern))
            )
            filters.append(
                or_(
                    College.normalized_name.like(pattern),
                    func.lower(func.coalesce(College.short_code, "")).like(pattern),
                    College.id.in_(alias_subq),
                )
            )

        count_stmt = select(func.count(College.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(College)
            .options(selectinload(College.aliases))
            .where(*filters)
            .order_by(College.canonical_name.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        return rows, total

    async def get_by_id(self, college_id: UUID) -> College | None:
        stmt = (
            select(College)
            .options(selectinload(College.aliases))
            .where(College.id == college_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_normalized_name(self, normalized_name: str) -> College | None:
        stmt = select(College).where(College.normalized_name == normalized_name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_alias_by_normalized(self, normalized_alias: str) -> CollegeAlias | None:
        stmt = select(CollegeAlias).where(CollegeAlias.normalized_alias == normalized_alias)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_college(self, college: College) -> College:
        self.session.add(college)
        await self.session.flush()
        return college

    async def create_alias(self, alias: CollegeAlias) -> CollegeAlias:
        self.session.add(alias)
        await self.session.flush()
        return alias
