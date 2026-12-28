"""Phase 2 SQLAlchemy 2.x models: Dynamic Capability Registry and agent persistence."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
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


class Capability(TimestampMixin, Base):
    __tablename__ = "capabilities"
    __table_args__ = (
        CheckConstraint("capability_id ~ '^[a-z0-9][a-z0-9._-]{2,80}$'", name="id_format"),
        CheckConstraint(
            "action_type IN ('NAVIGATE', 'OPEN_MODAL', 'CLOSE_MODAL', 'OPEN_DRAWER', "
            "'SELECT_TAB', 'OPEN_PANEL', 'DISPLAY_FORM', 'API_READ', 'API_WRITE')",
            name="action_type",
        ),
        CheckConstraint("risk_level IN ('low', 'medium', 'high')", name="risk"),
        CheckConstraint("status IN ('active', 'deprecated', 'disabled')", name="status"),
        CheckConstraint("version >= 1", name="version"),
        Index("idx_capabilities_active_module_page", "module", "page", postgresql_where=text("status = 'active'")),
        Index("idx_capabilities_keywords_gin", "keywords", postgresql_using="gin"),
        Index("idx_capabilities_desc_trgm", "description", postgresql_using="gin", postgresql_ops={"description": "gin_trgm_ops"}),
    )

    capability_id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[str] = mapped_column(Text, nullable=False)
    route_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    target: Mapped[str] = mapped_column(Text, nullable=False)
    component_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    handler_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_schema: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{\"type\":\"object\",\"properties\":{},\"additionalProperties\":false}'::jsonb"),
    )
    required_permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("ARRAY[]::text[]"))
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("ARRAY[]::text[]"))
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    risk_level: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'low'"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class CapabilityVersion(Base):
    __tablename__ = "capability_versions"
    __table_args__ = (UniqueConstraint("capability_id", "version", name="uq_capability_versions"),)

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    capability_id: Mapped[str] = mapped_column(Text, ForeignKey("capabilities.capability_id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class AgentConversation(TimestampMixin, Base):
    __tablename__ = "agent_conversations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived', 'deleted')", name="status"),
        Index("idx_agent_conv_user_last_msg", "user_id", text("last_message_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'New Conversation'"))
    last_page: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_module: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class AgentMessage(Base):
    __tablename__ = "agent_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'tool', 'system')", name="role"),
        Index("idx_agent_msg_conv_created", "conversation_id", text("created_at ASC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    conversation_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("agent_conversations.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    pending_approval_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_pending_approvals.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class AgentPendingApproval(Base):
    __tablename__ = "agent_pending_approvals"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'expired', 'executed')", name="status"),
        Index("idx_agent_approvals_user_pending", "user_id", "status", "expires_at", postgresql_where=text("status = 'pending'")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()"))
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("agent_conversations.id", ondelete="CASCADE"), nullable=False)
    capability_id: Mapped[str] = mapped_column(Text, ForeignKey("capabilities.capability_id", ondelete="RESTRICT"), nullable=False)
    checkpoint_id: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_arguments: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
