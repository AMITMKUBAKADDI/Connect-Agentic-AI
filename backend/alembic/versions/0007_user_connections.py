"""In-app peer connections between registered users (`public.user_connections`).

Enforces symmetric uniqueness so at most ONE connection row exists between any two users,
preserves college-first status (`MATCHED` / `COLLEGE_MISMATCH` / `COLLEGE_UNVERIFIED`),
and supports manual Accept / Decline plus AI-assisted approved requests.

Revision ID: 0007_user_connections
Revises: 0006_profile_search_indexes
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_user_connections"
down_revision: str | None = "0006_profile_search_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE public.user_connections (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_id         UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    recipient_id         UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    status               TEXT NOT NULL DEFAULT 'PENDING',
    college_match_status TEXT NOT NULL DEFAULT 'COLLEGE_UNVERIFIED',
    message              TEXT,
    responded_at         TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_user_connections_no_self CHECK (requester_id <> recipient_id),
    CONSTRAINT chk_user_connections_status CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED')),
    CONSTRAINT chk_user_connections_college CHECK (
        college_match_status IN ('MATCHED', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED')
    )
);

CREATE UNIQUE INDEX uq_user_connections_pair
    ON public.user_connections (LEAST(requester_id, recipient_id), GREATEST(requester_id, recipient_id));

CREATE INDEX idx_user_connections_recipient
    ON public.user_connections (recipient_id, status);

CREATE INDEX idx_user_connections_requester
    ON public.user_connections (requester_id, status);

CREATE TRIGGER trg_user_connections_updated_at
    BEFORE UPDATE ON public.user_connections
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.user_connections ENABLE ROW LEVEL SECURITY;

CREATE POLICY user_connections_participants_select
    ON public.user_connections FOR SELECT TO authenticated
    USING (requester_id = auth.uid() OR recipient_id = auth.uid());

CREATE POLICY user_connections_requester_insert
    ON public.user_connections FOR INSERT TO authenticated
    WITH CHECK (requester_id = auth.uid());

CREATE POLICY user_connections_recipient_update
    ON public.user_connections FOR UPDATE TO authenticated
    USING (recipient_id = auth.uid())
    WITH CHECK (recipient_id = auth.uid());

UPDATE public.capabilities
SET
    description = 'Send a safe connection request to a registered app user OR prepare a human-in-the-loop REQUEST_PENDING workflow for a matched placement student. Enforces college-first verification and never scrapes LinkedIn or fakes REQUEST_SENT. Requires user confirmation.',
    version = 2
WHERE capability_id = 'networking.send_connection_request';

INSERT INTO public.capability_versions (capability_id, version, schema_snapshot, change_note)
SELECT
    capability_id,
    version,
    jsonb_build_object(
        'action_type', action_type,
        'handler_key', handler_key,
        'requires_confirmation', requires_confirmation,
        'input_schema', input_schema
    ),
    'Support direct in-app connection requests between registered users'
FROM public.capabilities
WHERE capability_id = 'networking.send_connection_request'
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capability_versions
WHERE capability_id = 'networking.send_connection_request' AND version = 2;

UPDATE public.capabilities
SET
    description = 'Enforce college-first matching and already-connected checks, then prepare a human-in-the-loop connection request (REQUEST_PENDING with LinkedIn link and message draft). NEVER scrapes LinkedIn or fakes REQUEST_SENT. Requires user confirmation.',
    version = 1
WHERE capability_id = 'networking.send_connection_request';

DROP TABLE IF EXISTS public.user_connections CASCADE;
"""
    )
