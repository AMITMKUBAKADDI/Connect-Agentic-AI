"""Candidate LinkedIn profile model (authorized API or user-provided only)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class LinkedInProfile(TimestampMixin, Base):
    __tablename__ = "linkedin_profiles"
    __table_args__ = (
        CheckConstraint("provider_type IN ('authorized_api', 'user_provided', 'manual_import')", name="provider_type"),
        CheckConstraint("graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040", name="grad_year"),
        CheckConstraint(
            "external_profile_id IS NOT NULL OR canonical_profile_url IS NOT NULL OR length(btrim(full_name)) > 0",
            name="identifier_present",
        ),
        Index("idx_linkedin_profiles_user_name", "user_id", "normalized_name"),
        Index("idx_linkedin_profiles_college_id", "resolved_college_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    provider_type: Mapped[str] = mapped_column(Text, nullable=False)
    external_profile_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    canonical_profile_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_company: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_college_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_college_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_college_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True)
    branch: Mapped[str | None] = mapped_column(Text, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
