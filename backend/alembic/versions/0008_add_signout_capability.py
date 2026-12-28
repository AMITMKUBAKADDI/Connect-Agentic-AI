"""Register global `auth.sign_out` UI capability (opens existing Sign Out confirmation modal).

Notice why NO new Python tool function or LangGraph node is needed:
- The agent already has 3 generic tools (`discover_capabilities`, `get_capability_details`, `execute_capability`).
- Adding a row here immediately makes Sign Out discoverable, inspectable, and executable.
- `route_path` is NULL because the Sign Out confirmation modal lives globally in AppShell,
  so it opens directly from ANY page without navigating away.

Revision ID: 0008_add_signout_capability
Revises: 0007_user_connections
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_add_signout_capability"
down_revision: str | None = "0007_user_connections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
INSERT INTO public.capabilities (
    capability_id, name, description, module, page, route_path,
    action_type, target, component_id, handler_key,
    input_schema, required_permissions, keywords,
    requires_confirmation, risk_level, version
) VALUES (
    'auth.sign_out',
    'Sign Out',
    'Open the Sign Out confirmation dialog so the user can safely log out. Available on every page via the bottom-left sidebar Sign out icon (never signs out without confirmation).',
    'auth', 'global', NULL,
    'OPEN_MODAL', 'sign_out_confirm', 'sign-out-modal', NULL,
    '{"type": "object", "properties": {}, "additionalProperties": false}'::JSONB,
    ARRAY['ui:navigate'],
    ARRAY['sign out', 'signout', 'log out', 'logout', 'exit', 'leave account', 'sign off'],
    FALSE, 'medium', 1
)
ON CONFLICT (capability_id) DO NOTHING;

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
    'Register global auth.sign_out OPEN_MODAL capability'
FROM public.capabilities
WHERE capability_id = 'auth.sign_out'
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capabilities
WHERE capability_id = 'auth.sign_out';
"""
    )
