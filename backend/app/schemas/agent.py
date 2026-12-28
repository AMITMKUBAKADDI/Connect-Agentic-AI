"""Phase 2 Pydantic schemas for Capability Registry manifest and Agent Chat (Step 2.1)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CapabilityManifestItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    capability_id: str
    name: str
    description: str
    module: str
    page: str
    route_path: str | None = None
    action_type: str
    target: str
    component_id: str | None = None
    requires_confirmation: bool
    risk_level: str
    status: str
    version: int


class CapabilityManifestResponse(BaseModel):
    count: int
    items: list[CapabilityManifestItem]


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=140)
    current_page: str | None = Field(default="/dashboard", max_length=120)
    current_module: str | None = Field(default=None, max_length=60)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    last_page: str | None = None
    last_module: str | None = None
    status: str
    last_message_at: datetime
    created_at: datetime


class AgentMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AgentChatRequest(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=2000)
    current_page: str = Field(default="/dashboard", max_length=120)
    current_module: str | None = Field(default=None, max_length=60)
    mode: Literal["agent", "ask"] = "agent"


class AgentChatResponse(BaseModel):
    conversation_id: UUID
    mode: Literal["agent", "ask"] = "agent"
    reply: str
    discovered_capabilities: list[dict[str, Any]] = Field(default_factory=list)
    selected_capability: dict[str, Any] | None = None
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    domain_results: list[dict[str, Any]] = Field(default_factory=list)
    pending_approval: dict[str, Any] | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    assistant_message_id: UUID


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class ApprovalDecisionResponse(BaseModel):
    approval_id: UUID
    status: str
    capability_id: str
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    domain_result: dict[str, Any] | None = None
    message: str
