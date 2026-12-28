"""College master and alias schemas (manual creation supported, zero dummy seed)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AliasSource = Literal["admin_curated", "official_abbreviation", "user_approved", "imported"]


class CollegeAliasResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    alias_name: str
    normalized_alias: str
    source: str
    is_active: bool
    created_at: datetime


class CollegeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    canonical_name: str
    normalized_name: str
    short_code: str | None = None
    city: str | None = None
    state: str | None = None
    country: str
    is_verified: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
    aliases: list[CollegeAliasResponse] = Field(default_factory=list)


class CollegeCreateRequest(BaseModel):
    canonical_name: str = Field(min_length=2, max_length=200)
    short_code: str | None = Field(default=None, max_length=30)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str = Field(default="India", max_length=100)


class CollegeAliasCreateRequest(BaseModel):
    alias_name: str = Field(min_length=2, max_length=200)
    source: AliasSource = "admin_curated"
