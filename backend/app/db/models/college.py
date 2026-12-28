"""Canonical college master and alias models (Priority-1 matching foundation)."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class College(TimestampMixin, Base):
    __tablename__ = "colleges"
    __table_args__ = (
        UniqueConstraint("normalized_name", name="uq_colleges_normalized_name"),
        CheckConstraint(
            "length(btrim(canonical_name)) > 0 AND length(btrim(normalized_name)) > 0 "
            "AND normalized_name = lower(btrim(normalized_name))",
            name="names_nonempty",
        ),
        Index("idx_colleges_norm_trgm", "normalized_name", postgresql_using="gin", postgresql_ops={"normalized_name": "gin_trgm_ops"}),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False)
    short_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'India'"))
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    aliases: Mapped[list[CollegeAlias]] = relationship(back_populates="college", cascade="all, delete-orphan")


class CollegeAlias(TimestampMixin, Base):
    __tablename__ = "college_aliases"
    __table_args__ = (
        UniqueConstraint("normalized_alias", name="uq_college_aliases_normalized"),
        CheckConstraint(
            "length(btrim(alias_name)) > 0 AND length(btrim(normalized_alias)) > 0 "
            "AND normalized_alias = lower(btrim(normalized_alias))",
            name="nonempty",
        ),
        CheckConstraint(
            "source IN ('admin_curated', 'official_abbreviation', 'user_approved', 'imported')",
            name="source",
        ),
        Index("idx_college_aliases_college_id", "college_id"),
        Index("idx_college_aliases_norm_trgm", "normalized_alias", postgresql_using="gin", postgresql_ops={"normalized_alias": "gin_trgm_ops"}),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    college_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False)
    alias_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_alias: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'admin_curated'"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    college: Mapped[College] = relationship(back_populates="aliases")
