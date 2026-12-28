"""Phase 2: Simplify search capability schema (remove mode/binary search options).

Keeps indexed PostgreSQL lookup (B-tree + pg_trgm GIN) completely transparent to users and the LLM.

Revision ID: 0005_simplify_search_capability
Revises: 0004_search_and_connect_caps
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_simplify_search_capability"
down_revision: str | None = "0004_search_and_connect_caps"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
UPDATE public.capabilities
SET
    name = 'Open Student Search',
    description = 'Navigate to the student search page to look up extracted students by name.',
    keywords = ARRAY['search page', 'find student page', 'search ui', 'open search'],
    version = 2
WHERE capability_id = 'search.open';

UPDATE public.capabilities
SET
    name = 'Search Students by Name',
    description = 'Search the user''s extracted students by name. Returns matching students with college-match status, LinkedIn URL, and connection status.',
    input_schema = '{"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 120}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "required": ["query"], "additionalProperties": false}'::JSONB,
    keywords = ARRAY['search', 'find', 'lookup', 'search student', 'find student', 'search by name'],
    version = 2
WHERE capability_id = 'networking.search_students';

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
    'Simplify search capability: remove algorithm mode knob, use indexed PostgreSQL lookup directly'
FROM public.capabilities
WHERE capability_id IN ('search.open', 'networking.search_students')
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capability_versions
WHERE capability_id IN ('search.open', 'networking.search_students') AND version = 2;

UPDATE public.capabilities
SET
    name = 'Open Student Search',
    description = 'Navigate to the manual student search page supporting PostgreSQL pg_trgm fuzzy search and O(log n) binary search.',
    keywords = ARRAY['search page', 'find student page', 'search ui', 'open search'],
    version = 1
WHERE capability_id = 'search.open';

UPDATE public.capabilities
SET
    name = 'Search Students by Name (pg_trgm / Binary Search)',
    description = 'Search the user''s extracted students by name using PostgreSQL pg_trgm fuzzy similarity (default) or O(log n) binary search. Returns college-match status, LinkedIn URL, and connection status.',
    input_schema = '{"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 120}, "mode": {"type": "string", "enum": ["pg_trgm", "binary"]}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "required": ["query"], "additionalProperties": false}'::JSONB,
    keywords = ARRAY['search', 'find', 'lookup', 'pg_trgm', 'binary search', 'fuzzy search', 'search student', 'find student', 'search by name'],
    version = 1
WHERE capability_id = 'networking.search_students';
"""
    )
