"""In-app peer connection model between two registered app users (`public.user_connections`)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UserConnection(TimestampMixin, Base):
    __tablename__ = "user_connections"
    __table_args__ = (
        CheckConstraint("requester_id <> recipient_id", name="no_self"),
        CheckConstraint("status IN ('PENDING', 'ACCEPTED', 'REJECTED')", name="status"),
        CheckConstraint(
            "college_match_status IN ('MATCHED', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED')",
            name="college",
        ),
        Index(
            "uq_user_connections_pair",
            func.least(text("requester_id"), text("recipient_id")),
            func.greatest(text("requester_id"), text("recipient_id")),
            unique=True,
        ),
        Index("idx_user_connections_recipient", "recipient_id", "status"),
        Index("idx_user_connections_requester", "requester_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    requester_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    recipient_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'PENDING'"))
    college_match_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'COLLEGE_UNVERIFIED'")
    )
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
