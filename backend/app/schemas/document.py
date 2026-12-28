"""Uploaded document and student review schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    storage_bucket: str
    storage_path: str
    original_filename: str
    file_extension: str
    mime_type: str
    file_size_bytes: int
    sha256_checksum: str
    original_headers: list[Any] = Field(default_factory=list)
    processing_status: str
    total_rows_detected: int
    valid_rows_count: int
    invalid_rows_count: int
    duplicate_rows_count: int
    error_summary: list[Any] = Field(default_factory=list)
    uploaded_at: datetime
    processed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    document: DocumentResponse
    job_id: UUID
    warnings: list[str] = Field(default_factory=list)


class StudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID
    source_row_number: int
    original_name: str
    normalized_name: str
    original_college_name: str | None = None
    normalized_college_name: str | None = None
    resolved_college_id: UUID | None = None
    branch: str | None = None
    graduation_year: int | None = None
    company_name: str | None = None
    job_title: str | None = None
    source_email: str | None = None
    source_linkedin_url: str | None = None
    raw_row_data: dict[str, Any] = Field(default_factory=dict)
    extraction_method: str
    validation_status: str
    validation_errors: list[Any] = Field(default_factory=list)
    possible_duplicate_group_key: str | None = None
    is_duplicate_flagged: bool
    user_approved: bool
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StudentUpdateRequest(BaseModel):
    original_name: str | None = Field(default=None, min_length=1, max_length=200)
    original_college_name: str | None = Field(default=None, max_length=250)
    branch: str | None = Field(default=None, max_length=120)
    graduation_year: int | None = Field(default=None, ge=1960, le=2040)
    company_name: str | None = Field(default=None, max_length=200)
    job_title: str | None = Field(default=None, max_length=200)
    source_email: str | None = Field(default=None, max_length=200)
    source_linkedin_url: str | None = Field(default=None, max_length=400)
    user_approved: bool | None = None


class BulkStudentApproveRequest(BaseModel):
    student_ids: list[UUID] = Field(min_length=1)
    approved: bool = True
