"""Candidate LinkedIn profile, college-first matching, and mutual-connection schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CandidateProfileCreateRequest(BaseModel):
    provider_type: Literal["authorized_api", "user_provided", "manual_import"] = "user_provided"
    external_profile_id: str | None = Field(default=None, max_length=160)
    profile_url: str | None = Field(default=None, max_length=400)
    full_name: str = Field(min_length=1, max_length=200)
    headline: str | None = Field(default=None, max_length=300)
    current_company: str | None = Field(default=None, max_length=200)
    original_college_name: str | None = Field(default=None, max_length=250)
    branch: str | None = Field(default=None, max_length=120)
    graduation_year: int | None = Field(default=None, ge=1960, le=2040)
    raw_evidence: dict[str, Any] = Field(default_factory=dict)


class LinkedInProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    provider_type: str
    external_profile_id: str | None = None
    profile_url: str | None = None
    canonical_profile_url: str | None = None
    full_name: str
    normalized_name: str
    headline: str | None = None
    current_company: str | None = None
    original_college_name: str | None = None
    normalized_college_name: str | None = None
    resolved_college_id: UUID | None = None
    branch: str | None = None
    graduation_year: int | None = None
    raw_evidence: dict[str, Any] = Field(default_factory=dict)
    fetched_at: datetime


class MutualCheckCreateRequest(BaseModel):
    mutual_count: int | None = Field(default=None, ge=0, le=5000)
    data_source: Literal["authorized_api", "user_declared", "manual_verified", "unavailable"] = "user_declared"
    evidence_note: str | None = Field(default=None, max_length=500)


class MutualCheckResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    match_id: UUID
    linkedin_profile_id: UUID
    check_status: str
    mutual_count: int | None = None
    configured_rule_type: str
    configured_threshold: int | None = None
    data_source: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    checked_at: datetime


class MatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    student_id: UUID
    linkedin_profile_id: UUID | None = None
    processing_job_id: UUID | None = None
    is_primary_candidate: bool
    college_match_status: str
    college_match_method: str
    college_match_evidence: dict[str, Any] = Field(default_factory=dict)
    secondary_signals: dict[str, Any] = Field(default_factory=dict)
    matching_decision: str
    decision_reason: str | None = None
    user_review_status: str
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    evaluated_at: datetime


class MatchReviewRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    manual_confirm_college: bool = False
    reason: str | None = Field(default=None, max_length=500)


class BatchMatchResponse(BaseModel):
    job_id: UUID
    processed_students: int
    matches_evaluated: int
    eligible_count: int
    college_mismatch_count: int
    college_unverified_count: int
    user_not_found_count: int
