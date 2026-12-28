"""Phase 2: Register Search Page + search_students + send_connection_request capabilities.

Structural capability metadata ONLY — zero dummy student/profile records.

Revision ID: 0004_search_and_connect_caps
Revises: 0003_domain_capabilities
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_search_and_connect_caps"
down_revision: str | None = "0003_domain_capabilities"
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
) VALUES
    (
        'search.open',
        'Open Student Search',
        'Navigate to the manual student search page supporting PostgreSQL pg_trgm fuzzy search and O(log n) binary search.',
        'search', 'search', '/search',
        'NAVIGATE', '/search', 'search-page', NULL,
        '{"type": "object", "properties": {}, "additionalProperties": false}'::JSONB,
        ARRAY['ui:navigate'],
        ARRAY['search page', 'find student page', 'search ui', 'open search'],
        FALSE, 'low', 1
    ),
    (
        'networking.search_students',
        'Search Students by Name (pg_trgm / Binary Search)',
        'Search the user''s extracted students by name using PostgreSQL pg_trgm fuzzy similarity (default) or O(log n) binary search. Returns college-match status, LinkedIn URL, and connection status.',
        'search', 'search', '/search',
        'API_READ', 'students.search', NULL, 'search_students',
        '{"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 120}, "mode": {"type": "string", "enum": ["pg_trgm", "binary"]}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "required": ["query"], "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['search', 'find', 'lookup', 'pg_trgm', 'binary search', 'fuzzy search', 'search student', 'find student', 'search by name'],
        FALSE, 'low', 1
    ),
    (
        'networking.send_connection_request',
        'Prepare / Send Safe Connection Request',
        'Enforce college-first matching and already-connected checks, then prepare a human-in-the-loop connection request (REQUEST_PENDING with LinkedIn link and message draft). NEVER scrapes LinkedIn or fakes REQUEST_SENT. Requires user confirmation.',
        'connections', 'connections', '/connections',
        'API_WRITE', 'connections.send_request', NULL, 'send_connection_request',
        '{"type": "object", "properties": {"student_name": {"type": "string", "maxLength": 160}, "match_id": {"type": "string"}, "existing_connection_status": {"type": "string", "enum": ["CONNECTED", "NOT_CONNECTED", "STATUS_UNVERIFIED"]}, "message_draft": {"type": "string", "maxLength": 1000}}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['connect', 'send request', 'connection request', 'connect to him', 'connect to her', 'connect with', 'reach out', 'invite'],
        TRUE, 'high', 1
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
    'Add student search (pg_trgm + binary) and safe connection request tool'
FROM public.capabilities
WHERE capability_id IN ('search.open', 'networking.search_students', 'networking.send_connection_request')
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capabilities
WHERE capability_id IN ('search.open', 'networking.search_students', 'networking.send_connection_request');
"""
    )
