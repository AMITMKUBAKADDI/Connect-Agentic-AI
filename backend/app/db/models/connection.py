"""Connection workflow request and immutable status history models (all 12 statuses)."""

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
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

ALL_CONNECTION_STATUSES = (
    "REQUEST_SENT",
    "ALREADY_CONNECTED",
    "USER_NOT_FOUND",
    "COLLEGE_MISMATCH",
    "COLLEGE_UNVERIFIED",
    "MUTUAL_CONNECTION_FAILED",
    "MUTUAL_CONNECTION_UNVERIFIED",
    "SKIPPED",
    "REQUEST_PENDING",
    "REQUEST_FAILED",
    "STATUS_UNVERIFIED",
    "MANUAL_REVIEW_REQUIRED",
)


class ConnectionRequest(TimestampMixin, Base):
    __tablename__ = "connection_requests"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_connection_requests_user_idem"),
        CheckConstraint(
            "existing_connection_status IN ('CONNECTED', 'NOT_CONNECTED', 'STATUS_UNVERIFIED', 'NOT_CHECKED')",
            name="existing_conn_status",
        ),
        CheckConstraint(
            "connection_status IN ('REQUEST_SENT', 'ALREADY_CONNECTED', 'USER_NOT_FOUND', "
            "'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', 'MUTUAL_CONNECTION_FAILED', "
            "'MUTUAL_CONNECTION_UNVERIFIED', 'SKIPPED', 'REQUEST_PENDING', 'REQUEST_FAILED', "
            "'STATUS_UNVERIFIED', 'MANUAL_REVIEW_REQUIRED')",
            name="status",
        ),
        CheckConstraint(
            "action_mode IN ('authorized_api', 'human_in_the_loop', 'none')",
            name="action_mode",
        ),
        CheckConstraint(
            "connection_status <> 'REQUEST_SENT' OR "
            "((confirmed_by_user = true OR provider_reference_id IS NOT NULL) AND sent_at IS NOT NULL)",
            name="request_sent_verified",
        ),
        CheckConstraint(
            "connection_status <> 'ALREADY_CONNECTED' OR existing_connection_status = 'CONNECTED'",
            name="already_connected_consistent",
        ),
        Index("idx_conn_req_user_status", "user_id", "connection_status", text("updated_at DESC")),
        Index("idx_conn_req_student", "student_id"),
        Index("idx_conn_req_job", "processing_job_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    match_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("student_profile_matches.id", ondelete="SET NULL"), nullable=True)
    linkedin_profile_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("linkedin_profiles.id", ondelete="SET NULL"), nullable=True)
    processing_job_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)

    existing_connection_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'NOT_CHECKED'"))
    connection_status: Mapped[str] = mapped_column(Text, nullable=False)
    action_mode: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'human_in_the_loop'"))
    provider_reference_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by_user: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    skip_or_failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class ConnectionStatusHistory(Base):
    __tablename__ = "connection_status_history"
    __table_args__ = (
        CheckConstraint("actor_type IN ('user', 'agent', 'system', 'provider')", name="actor_type"),
        Index("idx_csh_conn_req_time", "connection_request_id", text("created_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    connection_request_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("connection_requests.id", ondelete="CASCADE"), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_status: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_type: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'system'"))
    actor_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
