"""Audit log read schema."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None = None
    capability_id: str | None = None
    request_id: str | None = None
    outcome: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
