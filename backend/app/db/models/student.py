"""Extracted student placement record model (duplicate names explicitly allowed)."""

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
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Student(TimestampMixin, Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("document_id", "source_row_number", name="uq_students_doc_row"),
        CheckConstraint("source_row_number >= 1", name="row_positive"),
        CheckConstraint("length(btrim(original_name)) > 0", name="name_nonempty"),
        CheckConstraint("graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040", name="grad_year"),
        CheckConstraint(
            "extraction_method IN ('pymupdf', 'pdfplumber', 'openpyxl', 'xlrd', 'gemini_assisted', 'manual')",
            name="extraction_method",
        ),
        CheckConstraint(
            "validation_status IN ('PENDING_REVIEW', 'VALID', 'INCOMPLETE', 'INVALID', "
            "'DUPLICATE_FLAGGED', 'APPROVED', 'REJECTED')",
            name="validation_status",
        ),
        Index("idx_students_user_doc", "user_id", "document_id", "source_row_number"),
        Index("idx_students_user_norm_name", "user_id", "normalized_name"),
        Index("idx_students_name_trgm", "normalized_name", postgresql_using="gin", postgresql_ops={"normalized_name": "gin_trgm_ops"}),
        Index("idx_students_college_id", "resolved_college_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    original_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False)
    original_college_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_college_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_college_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True)
    branch: Mapped[str | None] = mapped_column(Text, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    company_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_linkedin_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_row_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    extraction_method: Mapped[str] = mapped_column(Text, nullable=False)
    validation_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'PENDING_REVIEW'"))
    validation_errors: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    possible_duplicate_group_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_duplicate_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    user_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
