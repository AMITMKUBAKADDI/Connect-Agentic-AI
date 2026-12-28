"""Register `profile.update` API_WRITE capability so the AI can update user profile fields safely.

Why this is safe:
- `input_schema` strictly allows ONLY 5 editable fields: full_name, college_name, department,
  graduation_year, linkedin_profile_url (`additionalProperties: false`).
  `email`, `role`, `id`, and `is_active` can NEVER be modified by the LLM.
- `requires_confirmation = TRUE` pauses execution until the user clicks Approve.
- Reuses existing `ProfileService.update_profile(...)` (auto-creates/links canonical college).

Revision ID: 0009_add_profile_update
Revises: 0008_add_signout_capability
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_add_profile_update"
down_revision: str | None = "0008_add_signout_capability"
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
    'profile.update',
    'Update My Profile',
    'Update one or more fields on the authenticated user''s profile: full_name, college_name (auto-creates canonical college if new), department, graduation_year, or linkedin_profile_url. Only specified fields are changed. Cannot change email or role. Requires user confirmation.',
    'settings', 'settings', '/settings',
    'API_WRITE', 'profile.update', NULL, 'update_profile',
    '{"type": "object", "properties": {"full_name": {"type": "string", "minLength": 1, "maxLength": 160}, "college_name": {"type": "string", "maxLength": 200}, "department": {"type": "string", "maxLength": 120}, "graduation_year": {"type": "integer", "minimum": 1960, "maximum": 2040}, "linkedin_profile_url": {"type": "string", "maxLength": 300}}, "additionalProperties": false}'::JSONB,
    ARRAY['ui:read'],
    ARRAY['update profile', 'edit profile', 'change profile', 'set college', 'update college', 'change college', 'update branch', 'change branch', 'department', 'graduation year', 'linkedin url', 'full name', 'my name', 'set name', 'save profile'],
    TRUE, 'medium', 1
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
    'Add safe confirmation-gated profile.update API_WRITE capability'
FROM public.capabilities
WHERE capability_id = 'profile.update'
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capabilities
WHERE capability_id = 'profile.update';
"""
    )
