"""Application user profile and configurable networking settings models."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Profile(TimestampMixin, Base):
    """Maps 1:1 to Supabase auth.users(id)."""

    __tablename__ = "profiles"
    __table_args__ = (
        UniqueConstraint("email", name="uq_profiles_email"),
        CheckConstraint("role IN ('student', 'admin')", name="role"),
        CheckConstraint("graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040", name="grad_year"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'student'"))
    college_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True)
    department: Mapped[str | None] = mapped_column(Text, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    linkedin_profile_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    networking_settings: Mapped[UserNetworkingSettings | None] = relationship(
        back_populates="profile", uselist=False, cascade="all, delete-orphan"
    )


class UserNetworkingSettings(TimestampMixin, Base):
    """Stores user-configured mutual-connection rules (no invented default threshold)."""

    __tablename__ = "user_networking_settings"
    __table_args__ = (
        CheckConstraint(
            "mutual_rule_type IN ('UNCONFIGURED', 'MINIMUM_COUNT', 'AT_LEAST_ONE', 'MANUAL_VERIFY', 'BYPASS_WITH_CONFIRMATION')",
            name="mutual_rule_type",
        ),
        CheckConstraint(
            "(mutual_rule_type = 'MINIMUM_COUNT' AND min_mutual_connections IS NOT NULL AND min_mutual_connections >= 1) "
            "OR (mutual_rule_type <> 'MINIMUM_COUNT' AND (min_mutual_connections IS NULL OR min_mutual_connections >= 0))",
            name="mutual_threshold_consistency",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    mutual_rule_type: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'UNCONFIGURED'"))
    min_mutual_connections: Mapped[int | None] = mapped_column(Integer, nullable=True)
    require_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    auto_skip_mismatch: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    profile: Mapped[Profile] = relationship(back_populates="networking_settings")
