"""Phase 2 Step 2.5: Register 5 real networking domain capabilities (API_READ / API_WRITE).

Structural capability metadata ONLY — zero dummy student/profile data.

Revision ID: 0003_domain_capabilities
Revises: 0002_phase2_capabilities
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_domain_capabilities"
down_revision: str | None = "0002_phase2_capabilities"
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
        'networking.list_documents',
        'List Uploaded Placement Documents',
        'Read the current user''s uploaded PDF/Excel placement documents with row counts and validation totals.',
        'documents', 'documents', '/documents',
        'API_READ', 'documents.list', NULL, 'list_documents',
        '{"type": "object", "properties": {}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['list documents', 'my files', 'uploaded files', 'placement files', 'how many documents', 'show documents'],
        FALSE, 'low', 1
    ),
    (
        'networking.list_college_matched_students',
        'List College-Matched Students',
        'Return students whose candidate profile PASSED Priority-1 mandatory college matching. Optional filter by college_query.',
        'matching', 'matching', '/matching',
        'API_READ', 'matches.college_matched', NULL, 'list_college_matched_students',
        '{"type": "object", "properties": {"college_query": {"type": "string", "maxLength": 120}, "document_id": {"type": "string"}}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['college matched', 'matched rvce', 'which students matched', 'passed college', 'matched students', 'verified college'],
        FALSE, 'low', 1
    ),
    (
        'networking.list_already_connected',
        'List Already-Connected Students',
        'Return students already marked ALREADY_CONNECTED for the authenticated user (no duplicate requests needed).',
        'connections', 'connections', '/connections',
        'API_READ', 'connections.already_connected', NULL, 'list_already_connected',
        '{"type": "object", "properties": {}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['already connected', 'who is connected', 'connected students', 'existing connections'],
        FALSE, 'low', 1
    ),
    (
        'networking.get_status_summary',
        'Get 12-Status Networking Summary',
        'Return live counts across all 12 canonical connection statuses (REQUEST_SENT, ALREADY_CONNECTED, COLLEGE_MISMATCH, etc.) for the current user.',
        'reports', 'reports', '/reports',
        'API_READ', 'connections.status_summary', NULL, 'get_status_summary',
        '{"type": "object", "properties": {"document_id": {"type": "string"}}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['status summary', 'stats', 'statistics', 'counts', 'how many sent', 'mismatch count', 'skipped count', 'summary'],
        FALSE, 'low', 1
    ),
    (
        'networking.generate_excel_report',
        'Generate Auditable Excel Status Report',
        'Generate and privately store a new versioned 4-sheet Excel (.xlsx) status report preserving all original columns plus 16 audit columns. Requires user confirmation.',
        'reports', 'reports', '/reports',
        'API_WRITE', 'reports.generate_excel', NULL, 'generate_excel_report',
        '{"type": "object", "properties": {"document_id": {"type": "string"}}, "additionalProperties": false}'::JSONB,
        ARRAY['networking:read'],
        ARRAY['generate report', 'excel report', 'export excel', 'create report', 'download report', 'generate my excel report'],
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
    'Step 2.5 real networking domain capability registration'
FROM public.capabilities
WHERE capability_id LIKE 'networking.%'
ON CONFLICT (capability_id, version) DO NOTHING;
"""
    )


def downgrade() -> None:
    op.execute(
        """
DELETE FROM public.capabilities WHERE capability_id LIKE 'networking.%';
"""
    )
