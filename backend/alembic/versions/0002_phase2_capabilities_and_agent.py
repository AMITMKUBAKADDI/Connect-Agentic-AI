"""Phase 2 schema: Dynamic Capability Registry, agent conversations, messages, pending approvals, RLS.

Registers structural metadata for the actual app pages/tabs/modals only (NO dummy user/student data).

Revision ID: 0002_phase2_capabilities
Revises: 0001_phase1_core_schema
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_phase2_capabilities"
down_revision: str | None = "0001_phase1_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
-- Dynamic Capability Registry
CREATE TABLE public.capabilities (
    capability_id         TEXT PRIMARY KEY,
    name                  TEXT NOT NULL,
    description           TEXT NOT NULL,
    module                TEXT NOT NULL,
    page                  TEXT NOT NULL,
    route_path            TEXT,
    action_type           TEXT NOT NULL,
    target                TEXT NOT NULL,
    component_id          TEXT,
    handler_key           TEXT,
    input_schema          JSONB NOT NULL DEFAULT '{"type": "object", "properties": {}, "additionalProperties": false}'::JSONB,
    required_permissions  TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    keywords              TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    requires_confirmation BOOLEAN NOT NULL DEFAULT FALSE,
    risk_level            TEXT NOT NULL DEFAULT 'low',
    status                TEXT NOT NULL DEFAULT 'active',
    version               INTEGER NOT NULL DEFAULT 1,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_capabilities_id_format CHECK (capability_id ~ '^[a-z0-9][a-z0-9._-]{2,80}$'),
    CONSTRAINT chk_capabilities_action_type CHECK (
        action_type IN (
            'NAVIGATE', 'OPEN_MODAL', 'CLOSE_MODAL', 'OPEN_DRAWER',
            'SELECT_TAB', 'OPEN_PANEL', 'DISPLAY_FORM',
            'API_READ', 'API_WRITE'
        )
    ),
    CONSTRAINT chk_capabilities_risk CHECK (risk_level IN ('low', 'medium', 'high')),
    CONSTRAINT chk_capabilities_status CHECK (status IN ('active', 'deprecated', 'disabled')),
    CONSTRAINT chk_capabilities_version CHECK (version >= 1)
);
CREATE TRIGGER trg_capabilities_updated_at
    BEFORE UPDATE ON public.capabilities
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.capability_versions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    capability_id   TEXT NOT NULL REFERENCES public.capabilities(capability_id) ON DELETE CASCADE,
    version         INTEGER NOT NULL,
    schema_snapshot JSONB NOT NULL,
    change_note     TEXT,
    published_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_capability_versions UNIQUE (capability_id, version)
);

-- Agent Conversations, Messages & Pending Human Approvals
CREATE TABLE public.agent_conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    title           TEXT NOT NULL DEFAULT 'New Conversation',
    last_page       TEXT,
    last_module     TEXT,
    status          TEXT NOT NULL DEFAULT 'active',
    last_message_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_agent_conv_status CHECK (status IN ('active', 'archived', 'deleted'))
);
CREATE TRIGGER trg_agent_conversations_updated_at
    BEFORE UPDATE ON public.agent_conversations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.agent_messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id     UUID NOT NULL REFERENCES public.agent_conversations(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    role                TEXT NOT NULL,
    content             TEXT NOT NULL,
    structured_payload  JSONB NOT NULL DEFAULT '{}'::JSONB,
    pending_approval_id UUID,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_agent_msg_role CHECK (role IN ('user', 'assistant', 'tool', 'system'))
);

CREATE TABLE public.agent_pending_approvals (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id            UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    conversation_id    UUID NOT NULL REFERENCES public.agent_conversations(id) ON DELETE CASCADE,
    capability_id      TEXT NOT NULL REFERENCES public.capabilities(capability_id) ON DELETE RESTRICT,
    checkpoint_id      TEXT NOT NULL,
    proposed_arguments JSONB NOT NULL DEFAULT '{}'::JSONB,
    reason             TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'pending',
    expires_at         TIMESTAMPTZ NOT NULL,
    decided_at         TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_approval_status CHECK (
        status IN ('pending', 'approved', 'rejected', 'expired', 'executed')
    )
);

ALTER TABLE public.agent_messages
    ADD CONSTRAINT fk_agent_messages_pending_approval
    FOREIGN KEY (pending_approval_id)
    REFERENCES public.agent_pending_approvals(id)
    ON DELETE SET NULL;

-- Link deferred audit_logs.capability_id FK
ALTER TABLE public.audit_logs
    ADD CONSTRAINT fk_audit_logs_capability
    FOREIGN KEY (capability_id)
    REFERENCES public.capabilities(capability_id)
    ON DELETE SET NULL;

-- Indexes
CREATE INDEX idx_capabilities_active_module_page ON public.capabilities (module, page) WHERE status = 'active';
CREATE INDEX idx_capabilities_keywords_gin ON public.capabilities USING GIN (keywords);
CREATE INDEX idx_capabilities_desc_trgm ON public.capabilities USING GIN (description gin_trgm_ops);
CREATE INDEX idx_agent_conv_user_last_msg ON public.agent_conversations (user_id, last_message_at DESC);
CREATE INDEX idx_agent_msg_conv_created ON public.agent_messages (conversation_id, created_at ASC);
CREATE INDEX idx_agent_approvals_user_pending ON public.agent_pending_approvals (user_id, status, expires_at)
    WHERE status = 'pending';

-- Row Level Security (RLS)
ALTER TABLE public.capabilities            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.capability_versions     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_conversations     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_messages          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_pending_approvals ENABLE ROW LEVEL SECURITY;

CREATE POLICY capabilities_read_auth ON public.capabilities FOR SELECT TO authenticated USING (status = 'active');
CREATE POLICY capability_versions_read_auth ON public.capability_versions FOR SELECT TO authenticated USING (TRUE);
CREATE POLICY agent_conv_own_all ON public.agent_conversations FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY agent_msg_own_all ON public.agent_messages FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY agent_approvals_own_all ON public.agent_pending_approvals FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- Register real UI navigation/tab/modal metadata for existing Phase 1 screens
-- (Structural capability metadata only — zero dummy user/student records!)
INSERT INTO public.capabilities (
    capability_id, name, description, module, page, route_path,
    action_type, target, component_id, keywords, risk_level, version
) VALUES
    (
        'dashboard.open', 'Open Dashboard',
        'Navigate to the main dashboard showing upload counts, verified sent requests, already connected totals, and recent documents.',
        'dashboard', 'dashboard', '/dashboard',
        'NAVIGATE', '/dashboard', 'dashboard-page',
        ARRAY['dashboard', 'home', 'overview', 'summary', 'stats'],
        'low', 1
    ),
    (
        'documents.open', 'Open Documents & Upload',
        'Navigate to the placement documents upload page to upload PDF, .xlsx, or .xls placement sheets and review extracted rows.',
        'documents', 'documents', '/documents',
        'NAVIGATE', '/documents', 'documents-page',
        ARRAY['upload', 'document', 'documents', 'excel', 'pdf', 'xlsx', 'xls', 'placement', 'file', 'sheet'],
        'low', 1
    ),
    (
        'matching.open', 'Open College-First Matching',
        'Navigate to the college-first matching page to inspect college verification evidence, add candidate profiles, and record mutual checks.',
        'matching', 'matching', '/matching',
        'NAVIGATE', '/matching', 'matching-page',
        ARRAY['match', 'matching', 'college', 'verify', 'mutual', 'candidate', 'duplicate', 'evidence'],
        'low', 1
    ),
    (
        'connections.open', 'Open Connections Queue',
        'Navigate to the connection workflow queue covering all 12 statuses including REQUEST_SENT, ALREADY_CONNECTED, SKIPPED, and status history.',
        'connections', 'connections', '/connections',
        'NAVIGATE', '/connections', 'connections-page',
        ARRAY['connection', 'connections', 'connected', 'request', 'sent', 'pending', 'skipped', 'history', 'linkedin'],
        'low', 1
    ),
    (
        'reports.open', 'Open Excel Reports',
        'Navigate to the auditable Excel reports page to generate and download 4-sheet status workbooks and view counts across all 12 statuses.',
        'reports', 'reports', '/reports',
        'NAVIGATE', '/reports', 'reports-page',
        ARRAY['report', 'reports', 'excel', 'xlsx', 'download', 'export', 'status report', 'audit'],
        'low', 1
    ),
    (
        'settings.open', 'Open Settings',
        'Navigate to the settings page to manage profile, college aliases, and mutual-connection validation rules.',
        'settings', 'settings', '/settings',
        'NAVIGATE', '/settings', 'settings-page',
        ARRAY['settings', 'preferences', 'config', 'configuration', 'account'],
        'low', 1
    ),
    (
        'settings.profile.select_tab', 'Open Profile Settings Tab',
        'Switch to the Profile tab inside Settings to update full name, college name, branch, graduation year, or LinkedIn URL.',
        'settings', 'settings', '/settings',
        'SELECT_TAB', 'profile', 'settings-tab-profile',
        ARRAY['profile', 'my profile', 'name', 'branch', 'department', 'graduation', 'linkedin url', 'college name'],
        'low', 1
    ),
    (
        'settings.colleges.select_tab', 'Open Colleges & Aliases Tab',
        'Switch to the Colleges & Aliases tab inside Settings to add canonical colleges and approved aliases like RVCE.',
        'settings', 'settings', '/settings',
        'SELECT_TAB', 'colleges', 'settings-tab-colleges',
        ARRAY['college', 'colleges', 'alias', 'aliases', 'rvce', 'canonical', 'add college', 'add alias'],
        'low', 1
    ),
    (
        'settings.networking.select_tab', 'Open Mutual-Connection Rule Tab',
        'Switch to the Mutual-Connection Rule tab inside Settings to configure the minimum mutual-connection threshold or manual review policy.',
        'settings', 'settings', '/settings',
        'SELECT_TAB', 'networking', 'settings-tab-networking',
        ARRAY['mutual', 'rule', 'threshold', 'mutual connection', 'minimum', 'policy', 'settings'],
        'low', 1
    ),
    (
        'settings.notifications.open_modal', 'Open Notifications Dialog',
        'Open the notification preferences modal on the Settings page (same-route if on /settings, otherwise navigates to /settings first).',
        'settings', 'settings', '/settings',
        'OPEN_MODAL', 'notifications-modal', 'notifications-modal',
        ARRAY['notification', 'notifications', 'alerts', 'email alerts', 'bell'],
        'low', 1
    )
ON CONFLICT (capability_id) DO NOTHING;

INSERT INTO public.capability_versions (capability_id, version, schema_snapshot, change_note)
SELECT
    capability_id,
    version,
    jsonb_build_object(
        'action_type', action_type,
        'route_path', route_path,
        'target', target,
        'component_id', component_id,
        'input_schema', input_schema
    ),
    'Initial Phase 2 Step 2.1 registration matching implemented Phase 1 UI'
FROM public.capabilities
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
ALTER TABLE public.audit_logs DROP CONSTRAINT IF EXISTS fk_audit_logs_capability;
DROP TABLE IF EXISTS public.agent_pending_approvals CASCADE;
DROP TABLE IF EXISTS public.agent_messages CASCADE;
DROP TABLE IF EXISTS public.agent_conversations CASCADE;
DROP TABLE IF EXISTS public.capability_versions CASCADE;
DROP TABLE IF EXISTS public.capabilities CASCADE;
"""
    )
