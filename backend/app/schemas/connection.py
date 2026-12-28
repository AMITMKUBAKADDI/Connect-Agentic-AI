"""Connection workflow, confirmation, status history, job, and Excel report schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConnectionPrepareRequest(BaseModel):
    match_id: UUID
    existing_connection_status: Literal["CONNECTED", "NOT_CONNECTED", "STATUS_UNVERIFIED"] = "STATUS_UNVERIFIED"
    message_draft: str | None = Field(default=None, max_length=1500)


class ConnectionConfirmRequest(BaseModel):
    action: Literal["REQUEST_SENT", "ALREADY_CONNECTED", "SKIPPED", "REQUEST_FAILED"]
    confirmed_by_user: bool = False
    provider_reference_id: str | None = Field(default=None, max_length=200)
    reason: str | None = Field(default=None, max_length=500)


class ConnectionRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    student_id: UUID
    match_id: UUID | None = None
    linkedin_profile_id: UUID | None = None
    processing_job_id: UUID | None = None
    idempotency_key: str
    existing_connection_status: str
    connection_status: str
    action_mode: str
    provider_reference_id: str | None = None
    message_draft: str | None = None
    confirmed_by_user: bool
    confirmed_at: datetime | None = None
    sent_at: datetime | None = None
    skip_or_failure_reason: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ConnectionHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    connection_request_id: UUID
    previous_status: str | None = None
    new_status: str
    reason: str | None = None
    actor_type: str
    actor_id: UUID | None = None
    created_at: datetime


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID | None = None
    job_type: str
    status: str
    idempotency_key: str
    total_items: int
    processed_items: int
    succeeded_items: int
    failed_items: int
    skipped_items: int
    attempt_count: int
    max_attempts: int
    last_error: str | None = None
    error_details: list[Any] = Field(default_factory=list)
    config_snapshot: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ExcelReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    document_id: UUID
    processing_job_id: UUID | None = None
    storage_bucket: str
    storage_path: str
    filename: str
    total_students: int
    summary_counts: dict[str, int] = Field(default_factory=dict)
    report_version: int
    generated_at: datetime


class ReportDownloadResponse(BaseModel):
    report_id: UUID
    filename: str
    signed_url: str
    expires_in_seconds: int


class DocumentStatsResponse(BaseModel):
    document_id: UUID
    total_students: int
    status_counts: dict[str, int]
