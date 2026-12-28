"""Profile and configurable mutual-connection settings schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MutualRuleType = Literal[
    "UNCONFIGURED",
    "MINIMUM_COUNT",
    "AT_LEAST_ONE",
    "MANUAL_VERIFY",
    "BYPASS_WITH_CONFIRMATION",
]


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str | None = None
    role: str
    college_id: UUID | None = None
    college_name: str | None = None
    department: str | None = None
    graduation_year: int | None = None
    linkedin_profile_url: str | None = None
    is_active: bool
    preferences: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    college_id: UUID | None = None
    college_name: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=120)
    graduation_year: int | None = Field(default=None, ge=1960, le=2040)
    linkedin_profile_url: str | None = Field(default=None, max_length=300)
    preferences: dict[str, Any] | None = None


class NetworkingSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    mutual_rule_type: MutualRuleType
    min_mutual_connections: int | None = None
    require_manual_review: bool
    auto_skip_mismatch: bool
    updated_at: datetime


class NetworkingSettingsUpdateRequest(BaseModel):
    mutual_rule_type: MutualRuleType | None = None
    min_mutual_connections: int | None = Field(default=None, ge=0, le=500)
    require_manual_review: bool | None = None
    auto_skip_mismatch: bool | None = None

    @model_validator(mode="after")
    def validate_threshold_for_rule(self) -> "NetworkingSettingsUpdateRequest":
        if self.mutual_rule_type == "MINIMUM_COUNT" and (
            self.min_mutual_connections is None or self.min_mutual_connections < 1
        ):
            raise ValueError("min_mutual_connections must be >= 1 when mutual_rule_type is MINIMUM_COUNT.")
        return self
