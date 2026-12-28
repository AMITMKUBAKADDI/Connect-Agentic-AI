"""Add persistent `public.notifications` table for connection alerts & offline reliability.

Persisting notifications in PostgreSQL ensures zero missed alerts even if a user is offline
or Render free tier restarts/sleeps. WebSocket pushes live updates on top when connected.

Revision ID: 0010_notifications
Revises: 0009_add_profile_update
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_notifications"
down_revision: str | None = "0009_add_profile_update"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE public.notifications (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    actor_id     UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    type         TEXT NOT NULL,
    title        TEXT NOT NULL,
    body         TEXT NOT NULL,
    reference_id UUID,
    link_path    TEXT,
    is_read      BOOLEAN NOT NULL DEFAULT false,
    read_at      TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_notifications_type CHECK (
        type IN ('CONNECTION_REQUEST', 'CONNECTION_ACCEPTED', 'CONNECTION_REJECTED', 'SYSTEM')
    )
);

CREATE INDEX idx_notifications_user_created
    ON public.notifications (user_id, created_at DESC);

CREATE INDEX idx_notifications_user_unread
    ON public.notifications (user_id, is_read)
    WHERE is_read = false;

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

CREATE POLICY notifications_own_select
    ON public.notifications FOR SELECT TO authenticated
    USING (user_id = auth.uid());

CREATE POLICY notifications_own_update
    ON public.notifications FOR UPDATE TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.notifications CASCADE;")
