"""Add search indexes on public.profiles and update search capability description.

Allows searching both:
- Registered app users (`public.profiles` — includes existing users immediately, zero fake docs)
- Private uploaded placement records (`public.students`)

Revision ID: 0006_profile_search_indexes
Revises: 0005_simplify_search_capability
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_profile_search_indexes"
down_revision: str | None = "0005_simplify_search_capability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
CREATE INDEX IF NOT EXISTS idx_profiles_active_name
    ON public.profiles (is_active, lower(coalesce(full_name, '')));

CREATE INDEX IF NOT EXISTS idx_profiles_full_name_trgm
    ON public.profiles USING GIN (lower(coalesce(full_name, '')) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_profiles_email_trgm
    ON public.profiles USING GIN (lower(email) gin_trgm_ops);

UPDATE public.capabilities
SET
    name = 'Search Students & Registered Users',
    description = 'Search both registered app users (by name or email) and your uploaded placement student records. Returns college, branch, LinkedIn URL, and matching/connection status when available.',
    keywords = ARRAY['search', 'find', 'lookup', 'search student', 'find student', 'search user', 'search by name', 'search email'],
    version = 3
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
    'Search both registered profiles and uploaded placement students (Option A)'
FROM public.capabilities
WHERE capability_id = 'networking.search_students'
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capability_versions
WHERE capability_id = 'networking.search_students' AND version = 3;

UPDATE public.capabilities
SET
    name = 'Search Students by Name',
    description = 'Search the user''s extracted students by name. Returns matching students with college-match status, LinkedIn URL, and connection status.',
    keywords = ARRAY['search', 'find', 'lookup', 'search student', 'find student', 'search by name'],
    version = 2
WHERE capability_id = 'networking.search_students';

DROP INDEX IF EXISTS public.idx_profiles_email_trgm;
DROP INDEX IF EXISTS public.idx_profiles_full_name_trgm;
DROP INDEX IF EXISTS public.idx_profiles_active_name;
"""
    )
