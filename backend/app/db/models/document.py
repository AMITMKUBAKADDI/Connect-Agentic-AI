"""Uploaded placement documents and recoverable processing job models."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UploadedDocument(TimestampMixin, Base):
    __tablename__ = "uploaded_documents"
    __table_args__ = (
        UniqueConstraint("storage_path", name="uq_uploaded_documents_storage_path"),
        CheckConstraint("file_extension IN ('pdf', 'xlsx', 'xls')", name="ext"),
        CheckConstraint("file_size_bytes > 0 AND file_size_bytes <= 10485760", name="size"),
        CheckConstraint(
            "processing_status IN ('UPLOADED', 'EXTRACTING', 'REVIEW_REQUIRED', 'APPROVED', "
            "'PROCESSING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED')",
            name="status",
        ),
        CheckConstraint(
            "total_rows_detected >= 0 AND valid_rows_count >= 0 "
            "AND invalid_rows_count >= 0 AND duplicate_rows_count >= 0",
            name="counts",
        ),
        Index("idx_uploaded_documents_user_created", "user_id", text("created_at DESC")),
        Index("idx_uploaded_documents_user_checksum", "user_id", "sha256_checksum"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    storage_bucket: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'rvce-documents'"))
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_extension: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(Text, nullable=False)
    original_headers: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    processing_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'UPLOADED'"))
    total_rows_detected: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    valid_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    invalid_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    duplicate_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_summary: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProcessingJob(TimestampMixin, Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_processing_jobs_user_idem"),
        CheckConstraint(
            "job_type IN ('DOCUMENT_EXTRACTION', 'STUDENT_MATCHING', 'CONNECTION_PREP', 'EXCEL_REPORT_GENERATION')",
            name="type",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED', 'CANCELLED')",
            name="status",
        ),
        CheckConstraint("attempt_count >= 0 AND max_attempts >= 1", name="attempts"),
        CheckConstraint(
            "total_items >= 0 AND processed_items >= 0 AND succeeded_items >= 0 "
            "AND failed_items >= 0 AND skipped_items >= 0",
            name="counts",
        ),
        Index("idx_processing_jobs_user_status", "user_id", "status", text("created_at DESC")),
        Index("idx_processing_jobs_document", "document_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True)
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'QUEUED'"))
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    processed_items: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    succeeded_items: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    failed_items: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    skipped_items: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_details: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
