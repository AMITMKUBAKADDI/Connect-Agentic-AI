"""College-first student-to-profile matching and mutual-connection check models."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class StudentProfileMatch(TimestampMixin, Base):
    __tablename__ = "student_profile_matches"
    __table_args__ = (
        CheckConstraint(
            "college_match_status IN ('MATCHED', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', 'NOT_EVALUATED')",
            name="college_match_status",
        ),
        CheckConstraint(
            "college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED', 'NONE', 'UNAVAILABLE')",
            name="college_match_method",
        ),
        CheckConstraint(
            "matching_decision IN ('ELIGIBLE', 'USER_NOT_FOUND', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', "
            "'MUTUAL_CONNECTION_FAILED', 'MUTUAL_CONNECTION_UNVERIFIED', 'MANUAL_REVIEW_REQUIRED', 'SKIPPED')",
            name="matching_decision",
        ),
        CheckConstraint(
            "user_review_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')",
            name="user_review_status",
        ),
        # DB-level college-first enforcement
        CheckConstraint(
            "matching_decision <> 'ELIGIBLE' OR college_match_status = 'MATCHED'",
            name="eligible_requires_college_match",
        ),
        CheckConstraint(
            "college_match_status <> 'MATCHED' OR college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED')",
            name="college_matched_requires_method",
        ),
        CheckConstraint(
            "matching_decision <> 'USER_NOT_FOUND' OR linkedin_profile_id IS NULL",
            name="user_not_found_no_profile",
        ),
        Index("idx_matches_user_decision", "user_id", "matching_decision"),
        Index("idx_matches_student_college", "student_id", "college_match_status"),
        Index("idx_matches_profile_id", "linkedin_profile_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    linkedin_profile_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("linkedin_profiles.id", ondelete="SET NULL"), nullable=True)
    processing_job_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True)
    is_primary_candidate: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    college_match_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'NOT_EVALUATED'"))
    college_match_method: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'NONE'"))
    college_match_evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    secondary_signals: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    matching_decision: Mapped[str] = mapped_column(Text, nullable=False)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    user_review_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'PENDING_REVIEW'"))
    reviewed_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class MutualConnectionCheck(Base):
    """Append-only history of Priority-2 mutual-connection verifications."""

    __tablename__ = "mutual_connection_checks"
    __table_args__ = (
        CheckConstraint(
            "check_status IN ('PASSED', 'MUTUAL_CONNECTION_FAILED', 'MUTUAL_CONNECTION_UNVERIFIED')",
            name="check_status",
        ),
        CheckConstraint("mutual_count IS NULL OR mutual_count >= 0", name="count_nonneg"),
        CheckConstraint("configured_threshold IS NULL OR configured_threshold >= 0", name="threshold_nonneg"),
        CheckConstraint(
            "data_source IN ('authorized_api', 'user_declared', 'manual_verified', 'unavailable')",
            name="data_source",
        ),
        CheckConstraint(
            "check_status <> 'PASSED' OR data_source <> 'unavailable'",
            name="passed_requires_source",
        ),
        CheckConstraint(
            "NOT (configured_rule_type = 'MINIMUM_COUNT' AND check_status = 'PASSED') "
            "OR (mutual_count IS NOT NULL AND configured_threshold IS NOT NULL AND mutual_count >= configured_threshold)",
            name="min_count_enforced",
        ),
        Index("idx_mutual_checks_match_time", "match_id", text("checked_at DESC")),
        Index("idx_mutual_checks_user_status", "user_id", "check_status"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    match_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("student_profile_matches.id", ondelete="CASCADE"), nullable=False)
    linkedin_profile_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("linkedin_profiles.id", ondelete="CASCADE"), nullable=False)
    check_status: Mapped[str] = mapped_column(Text, nullable=False)
    mutual_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    configured_rule_type: Mapped[str] = mapped_column(Text, nullable=False)
    configured_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_source: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
