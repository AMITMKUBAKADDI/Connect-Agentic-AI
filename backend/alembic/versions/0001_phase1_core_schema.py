"""Phase 1 core schema: colleges, profiles, documents, jobs, students, matches, connections, reports, audit, RLS.

NO dummy/seed data is inserted — user adds profiles and colleges manually.

Revision ID: 0001_phase1_core_schema
Revises: None
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_phase1_core_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
-- Extensions
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Auto-maintain updated_at timestamps
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- Colleges & Aliases
CREATE TABLE public.colleges (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_name  TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    short_code      TEXT,
    city            TEXT,
    state           TEXT,
    country         TEXT NOT NULL DEFAULT 'India',
    is_verified     BOOLEAN NOT NULL DEFAULT TRUE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_colleges_normalized_name UNIQUE (normalized_name),
    CONSTRAINT chk_colleges_names_nonempty CHECK (
        LENGTH(BTRIM(canonical_name)) > 0
        AND LENGTH(BTRIM(normalized_name)) > 0
        AND normalized_name = LOWER(BTRIM(normalized_name))
    )
);
CREATE TRIGGER trg_colleges_updated_at
    BEFORE UPDATE ON public.colleges
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.college_aliases (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id       UUID NOT NULL REFERENCES public.colleges(id) ON DELETE CASCADE,
    alias_name       TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    source           TEXT NOT NULL DEFAULT 'admin_curated',
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_college_aliases_normalized UNIQUE (normalized_alias),
    CONSTRAINT chk_college_aliases_nonempty CHECK (
        LENGTH(BTRIM(alias_name)) > 0
        AND LENGTH(BTRIM(normalized_alias)) > 0
        AND normalized_alias = LOWER(BTRIM(normalized_alias))
    ),
    CONSTRAINT chk_college_aliases_source CHECK (
        source IN ('admin_curated', 'official_abbreviation', 'user_approved', 'imported')
    )
);
CREATE TRIGGER trg_college_aliases_updated_at
    BEFORE UPDATE ON public.college_aliases
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- User Profiles & Settings (1:1 with Supabase auth.users)
CREATE TABLE public.profiles (
    id                   UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email                TEXT NOT NULL,
    full_name            TEXT,
    role                 TEXT NOT NULL DEFAULT 'student',
    college_id           UUID REFERENCES public.colleges(id) ON DELETE SET NULL,
    department           TEXT,
    graduation_year      INTEGER,
    linkedin_profile_url TEXT,
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    preferences          JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_profiles_email UNIQUE (email),
    CONSTRAINT chk_profiles_role CHECK (role IN ('student', 'admin')),
    CONSTRAINT chk_profiles_grad_year CHECK (
        graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040
    )
);
CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.user_networking_settings (
    user_id                UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    mutual_rule_type       TEXT NOT NULL DEFAULT 'UNCONFIGURED',
    min_mutual_connections INTEGER,
    require_manual_review  BOOLEAN NOT NULL DEFAULT TRUE,
    auto_skip_mismatch     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_mutual_rule_type CHECK (
        mutual_rule_type IN ('UNCONFIGURED', 'MINIMUM_COUNT', 'AT_LEAST_ONE', 'MANUAL_VERIFY', 'BYPASS_WITH_CONFIRMATION')
    ),
    CONSTRAINT chk_mutual_threshold_consistency CHECK (
        (mutual_rule_type = 'MINIMUM_COUNT' AND min_mutual_connections IS NOT NULL AND min_mutual_connections >= 1)
        OR (mutual_rule_type <> 'MINIMUM_COUNT' AND (min_mutual_connections IS NULL OR min_mutual_connections >= 0))
    )
);
CREATE TRIGGER trg_user_networking_settings_updated_at
    BEFORE UPDATE ON public.user_networking_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Auto-create profile & settings on Supabase Auth signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, full_name)
    VALUES (NEW.id, NEW.email, COALESCE(NEW.raw_user_meta_data ->> 'full_name', ''))
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.user_networking_settings (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- Uploaded Documents & Processing Jobs
CREATE TABLE public.uploaded_documents (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    storage_bucket       TEXT NOT NULL DEFAULT 'rvce-documents',
    storage_path         TEXT NOT NULL,
    original_filename    TEXT NOT NULL,
    file_extension       TEXT NOT NULL,
    mime_type            TEXT NOT NULL,
    file_size_bytes      BIGINT NOT NULL,
    sha256_checksum      TEXT NOT NULL,
    original_headers     JSONB NOT NULL DEFAULT '[]'::JSONB,
    processing_status    TEXT NOT NULL DEFAULT 'UPLOADED',
    total_rows_detected  INTEGER NOT NULL DEFAULT 0,
    valid_rows_count     INTEGER NOT NULL DEFAULT 0,
    invalid_rows_count   INTEGER NOT NULL DEFAULT 0,
    duplicate_rows_count INTEGER NOT NULL DEFAULT 0,
    error_summary        JSONB NOT NULL DEFAULT '[]'::JSONB,
    uploaded_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at         TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_uploaded_documents_storage_path UNIQUE (storage_path),
    CONSTRAINT chk_uploaded_documents_ext CHECK (file_extension IN ('pdf', 'xlsx', 'xls')),
    CONSTRAINT chk_uploaded_documents_size CHECK (file_size_bytes > 0 AND file_size_bytes <= 10485760),
    CONSTRAINT chk_uploaded_documents_status CHECK (
        processing_status IN (
            'UPLOADED', 'EXTRACTING', 'REVIEW_REQUIRED',
            'APPROVED', 'PROCESSING', 'COMPLETED',
            'COMPLETED_WITH_ERRORS', 'FAILED'
        )
    ),
    CONSTRAINT chk_uploaded_documents_counts CHECK (
        total_rows_detected >= 0 AND valid_rows_count >= 0
        AND invalid_rows_count >= 0 AND duplicate_rows_count >= 0
    )
);
CREATE TRIGGER trg_uploaded_documents_updated_at
    BEFORE UPDATE ON public.uploaded_documents
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TABLE public.processing_jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    document_id     UUID REFERENCES public.uploaded_documents(id) ON DELETE CASCADE,
    job_type        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'QUEUED',
    idempotency_key TEXT NOT NULL,
    total_items     INTEGER NOT NULL DEFAULT 0,
    processed_items INTEGER NOT NULL DEFAULT 0,
    succeeded_items INTEGER NOT NULL DEFAULT 0,
    failed_items    INTEGER NOT NULL DEFAULT 0,
    skipped_items   INTEGER NOT NULL DEFAULT 0,
    attempt_count   INTEGER NOT NULL DEFAULT 0,
    max_attempts    INTEGER NOT NULL DEFAULT 3,
    last_error      TEXT,
    error_details   JSONB NOT NULL DEFAULT '[]'::JSONB,
    config_snapshot JSONB NOT NULL DEFAULT '{}'::JSONB,
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    heartbeat_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_processing_jobs_user_idem UNIQUE (user_id, idempotency_key),
    CONSTRAINT chk_processing_jobs_type CHECK (
        job_type IN ('DOCUMENT_EXTRACTION', 'STUDENT_MATCHING', 'CONNECTION_PREP', 'EXCEL_REPORT_GENERATION')
    ),
    CONSTRAINT chk_processing_jobs_status CHECK (
        status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED', 'CANCELLED')
    ),
    CONSTRAINT chk_processing_jobs_attempts CHECK (attempt_count >= 0 AND max_attempts >= 1),
    CONSTRAINT chk_processing_jobs_counts CHECK (
        total_items >= 0 AND processed_items >= 0
        AND succeeded_items >= 0 AND failed_items >= 0 AND skipped_items >= 0
    )
);
CREATE TRIGGER trg_processing_jobs_updated_at
    BEFORE UPDATE ON public.processing_jobs
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Students (NO unique constraint on name!)
CREATE TABLE public.students (
    id                           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                      UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    document_id                  UUID NOT NULL REFERENCES public.uploaded_documents(id) ON DELETE CASCADE,
    source_row_number            INTEGER NOT NULL,
    original_name                TEXT NOT NULL,
    normalized_name              TEXT NOT NULL,
    original_college_name        TEXT,
    normalized_college_name      TEXT,
    resolved_college_id          UUID REFERENCES public.colleges(id) ON DELETE SET NULL,
    branch                       TEXT,
    graduation_year              INTEGER,
    company_name                 TEXT,
    job_title                    TEXT,
    source_email                 TEXT,
    source_linkedin_url          TEXT,
    raw_row_data                 JSONB NOT NULL DEFAULT '{}'::JSONB,
    extraction_method            TEXT NOT NULL,
    validation_status            TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    validation_errors            JSONB NOT NULL DEFAULT '[]'::JSONB,
    possible_duplicate_group_key TEXT,
    is_duplicate_flagged         BOOLEAN NOT NULL DEFAULT FALSE,
    user_approved                BOOLEAN NOT NULL DEFAULT FALSE,
    approved_at                  TIMESTAMPTZ,
    created_at                   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                   TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_students_doc_row UNIQUE (document_id, source_row_number),
    CONSTRAINT chk_students_row_positive CHECK (source_row_number >= 1),
    CONSTRAINT chk_students_name_nonempty CHECK (LENGTH(BTRIM(original_name)) > 0),
    CONSTRAINT chk_students_grad_year CHECK (graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040),
    CONSTRAINT chk_students_extraction_method CHECK (
        extraction_method IN ('pymupdf', 'pdfplumber', 'openpyxl', 'xlrd', 'gemini_assisted', 'manual')
    ),
    CONSTRAINT chk_students_validation_status CHECK (
        validation_status IN (
            'PENDING_REVIEW', 'VALID', 'INCOMPLETE', 'INVALID',
            'DUPLICATE_FLAGGED', 'APPROVED', 'REJECTED'
        )
    )
);
CREATE TRIGGER trg_students_updated_at
    BEFORE UPDATE ON public.students
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- LinkedIn Profiles
CREATE TABLE public.linkedin_profiles (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    provider_type           TEXT NOT NULL,
    external_profile_id     TEXT,
    profile_url             TEXT,
    canonical_profile_url   TEXT,
    full_name               TEXT NOT NULL,
    normalized_name         TEXT NOT NULL,
    headline                TEXT,
    current_company         TEXT,
    original_college_name   TEXT,
    normalized_college_name TEXT,
    resolved_college_id     UUID REFERENCES public.colleges(id) ON DELETE SET NULL,
    branch                  TEXT,
    graduation_year         INTEGER,
    raw_evidence            JSONB NOT NULL DEFAULT '{}'::JSONB,
    fetched_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_linkedin_provider_type CHECK (
        provider_type IN ('authorized_api', 'user_provided', 'manual_import')
    ),
    CONSTRAINT chk_linkedin_grad_year CHECK (graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040),
    CONSTRAINT chk_linkedin_identifier_present CHECK (
        external_profile_id IS NOT NULL OR canonical_profile_url IS NOT NULL OR LENGTH(BTRIM(full_name)) > 0
    )
);
CREATE UNIQUE INDEX uq_linkedin_profiles_user_canonical_url
    ON public.linkedin_profiles (user_id, canonical_profile_url)
    WHERE canonical_profile_url IS NOT NULL;
CREATE UNIQUE INDEX uq_linkedin_profiles_user_ext_id
    ON public.linkedin_profiles (user_id, provider_type, external_profile_id)
    WHERE external_profile_id IS NOT NULL;
CREATE TRIGGER trg_linkedin_profiles_updated_at
    BEFORE UPDATE ON public.linkedin_profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Student Profile Matches (College-First DB Enforced)
CREATE TABLE public.student_profile_matches (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    student_id             UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    linkedin_profile_id    UUID REFERENCES public.linkedin_profiles(id) ON DELETE SET NULL,
    processing_job_id      UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    is_primary_candidate   BOOLEAN NOT NULL DEFAULT FALSE,
    college_match_status   TEXT NOT NULL DEFAULT 'NOT_EVALUATED',
    college_match_method   TEXT NOT NULL DEFAULT 'NONE',
    college_match_evidence JSONB NOT NULL DEFAULT '{}'::JSONB,
    secondary_signals      JSONB NOT NULL DEFAULT '{}'::JSONB,
    matching_decision      TEXT NOT NULL,
    decision_reason        TEXT,
    user_review_status     TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    reviewed_by            UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    reviewed_at            TIMESTAMPTZ,
    evaluated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_college_match_status CHECK (
        college_match_status IN ('MATCHED', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', 'NOT_EVALUATED')
    ),
    CONSTRAINT chk_college_match_method CHECK (
        college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED', 'NONE', 'UNAVAILABLE')
    ),
    CONSTRAINT chk_matching_decision CHECK (
        matching_decision IN (
            'ELIGIBLE', 'USER_NOT_FOUND', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED',
            'MUTUAL_CONNECTION_FAILED', 'MUTUAL_CONNECTION_UNVERIFIED',
            'MANUAL_REVIEW_REQUIRED', 'SKIPPED'
        )
    ),
    CONSTRAINT chk_user_review_status CHECK (
        user_review_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')
    ),
    CONSTRAINT chk_eligible_requires_college_match CHECK (
        matching_decision <> 'ELIGIBLE' OR college_match_status = 'MATCHED'
    ),
    CONSTRAINT chk_college_matched_requires_method CHECK (
        college_match_status <> 'MATCHED'
        OR college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED')
    ),
    CONSTRAINT chk_user_not_found_no_profile CHECK (
        matching_decision <> 'USER_NOT_FOUND' OR linkedin_profile_id IS NULL
    )
);
CREATE UNIQUE INDEX uq_match_student_profile
    ON public.student_profile_matches (student_id, linkedin_profile_id)
    WHERE linkedin_profile_id IS NOT NULL;
CREATE UNIQUE INDEX uq_match_student_not_found
    ON public.student_profile_matches (student_id)
    WHERE linkedin_profile_id IS NULL AND matching_decision = 'USER_NOT_FOUND';
CREATE TRIGGER trg_student_profile_matches_updated_at
    BEFORE UPDATE ON public.student_profile_matches
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Mutual Connection Checks
CREATE TABLE public.mutual_connection_checks (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    match_id             UUID NOT NULL REFERENCES public.student_profile_matches(id) ON DELETE CASCADE,
    linkedin_profile_id  UUID NOT NULL REFERENCES public.linkedin_profiles(id) ON DELETE CASCADE,
    check_status         TEXT NOT NULL,
    mutual_count         INTEGER,
    configured_rule_type TEXT NOT NULL,
    configured_threshold INTEGER,
    data_source          TEXT NOT NULL,
    evidence             JSONB NOT NULL DEFAULT '{}'::JSONB,
    checked_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_mutual_check_status CHECK (
        check_status IN ('PASSED', 'MUTUAL_CONNECTION_FAILED', 'MUTUAL_CONNECTION_UNVERIFIED')
    ),
    CONSTRAINT chk_mutual_count_nonneg CHECK (mutual_count IS NULL OR mutual_count >= 0),
    CONSTRAINT chk_mutual_threshold_nonneg CHECK (configured_threshold IS NULL OR configured_threshold >= 0),
    CONSTRAINT chk_mutual_data_source CHECK (
        data_source IN ('authorized_api', 'user_declared', 'manual_verified', 'unavailable')
    ),
    CONSTRAINT chk_mutual_passed_requires_source CHECK (
        check_status <> 'PASSED' OR data_source <> 'unavailable'
    ),
    CONSTRAINT chk_mutual_min_count_enforced CHECK (
        NOT (configured_rule_type = 'MINIMUM_COUNT' AND check_status = 'PASSED')
        OR (mutual_count IS NOT NULL AND configured_threshold IS NOT NULL AND mutual_count >= configured_threshold)
    )
);

-- Connection Requests & Immutable History (All 12 Scenario-3 Statuses)
CREATE TABLE public.connection_requests (
    id                         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                    UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    student_id                 UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    match_id                   UUID REFERENCES public.student_profile_matches(id) ON DELETE SET NULL,
    linkedin_profile_id        UUID REFERENCES public.linkedin_profiles(id) ON DELETE SET NULL,
    processing_job_id          UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    idempotency_key            TEXT NOT NULL,
    existing_connection_status TEXT NOT NULL DEFAULT 'NOT_CHECKED',
    connection_status          TEXT NOT NULL,
    action_mode                TEXT NOT NULL DEFAULT 'human_in_the_loop',
    provider_reference_id      TEXT,
    message_draft              TEXT,
    confirmed_by_user          BOOLEAN NOT NULL DEFAULT FALSE,
    confirmed_at               TIMESTAMPTZ,
    sent_at                    TIMESTAMPTZ,
    skip_or_failure_reason     TEXT,
    evidence                   JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_connection_requests_user_idem UNIQUE (user_id, idempotency_key),
    CONSTRAINT chk_existing_conn_status CHECK (
        existing_connection_status IN ('CONNECTED', 'NOT_CONNECTED', 'STATUS_UNVERIFIED', 'NOT_CHECKED')
    ),
    CONSTRAINT chk_connection_status CHECK (
        connection_status IN (
            'REQUEST_SENT', 'ALREADY_CONNECTED', 'USER_NOT_FOUND',
            'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', 'MUTUAL_CONNECTION_FAILED',
            'MUTUAL_CONNECTION_UNVERIFIED', 'SKIPPED', 'REQUEST_PENDING',
            'REQUEST_FAILED', 'STATUS_UNVERIFIED', 'MANUAL_REVIEW_REQUIRED'
        )
    ),
    CONSTRAINT chk_connection_action_mode CHECK (
        action_mode IN ('authorized_api', 'human_in_the_loop', 'none')
    ),
    CONSTRAINT chk_request_sent_verified CHECK (
        connection_status <> 'REQUEST_SENT'
        OR ((confirmed_by_user = TRUE OR provider_reference_id IS NOT NULL) AND sent_at IS NOT NULL)
    ),
    CONSTRAINT chk_already_connected_consistent CHECK (
        connection_status <> 'ALREADY_CONNECTED' OR existing_connection_status = 'CONNECTED'
    )
);
CREATE UNIQUE INDEX uq_conn_user_profile_active
    ON public.connection_requests (user_id, linkedin_profile_id)
    WHERE linkedin_profile_id IS NOT NULL
      AND connection_status IN ('ALREADY_CONNECTED', 'REQUEST_PENDING', 'REQUEST_SENT');
CREATE UNIQUE INDEX uq_conn_user_student_match
    ON public.connection_requests (user_id, student_id, match_id)
    WHERE match_id IS NOT NULL;
CREATE TRIGGER trg_connection_requests_updated_at
    BEFORE UPDATE ON public.connection_requests
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Defense-in-depth trigger: block connection actions unless college MATCHED
CREATE OR REPLACE FUNCTION public.enforce_college_first_on_connection()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_college_status TEXT;
BEGIN
    IF NEW.connection_status IN ('REQUEST_PENDING', 'REQUEST_SENT', 'REQUEST_FAILED') THEN
        IF NEW.match_id IS NULL THEN
            RAISE EXCEPTION 'Cannot set connection_status=% without a verified match_id.', NEW.connection_status;
        END IF;

        SELECT college_match_status INTO v_college_status
        FROM public.student_profile_matches
        WHERE id = NEW.match_id AND user_id = NEW.user_id;

        IF v_college_status IS DISTINCT FROM 'MATCHED' THEN
            RAISE EXCEPTION 'College-first violation: match % has college_match_status=%, cannot proceed to %.',
                NEW.match_id, COALESCE(v_college_status, 'MISSING'), NEW.connection_status;
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_enforce_college_first_on_connection
    BEFORE INSERT OR UPDATE ON public.connection_requests
    FOR EACH ROW EXECUTE FUNCTION public.enforce_college_first_on_connection();

CREATE TABLE public.connection_status_history (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    connection_request_id UUID NOT NULL REFERENCES public.connection_requests(id) ON DELETE CASCADE,
    previous_status       TEXT,
    new_status            TEXT NOT NULL,
    reason                TEXT,
    actor_type            TEXT NOT NULL DEFAULT 'system',
    actor_id              UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    metadata              JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_csh_actor_type CHECK (actor_type IN ('user', 'agent', 'system', 'provider'))
);

-- Excel Reports & Audit Logs
CREATE TABLE public.excel_reports (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    document_id       UUID NOT NULL REFERENCES public.uploaded_documents(id) ON DELETE CASCADE,
    processing_job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    storage_bucket    TEXT NOT NULL DEFAULT 'rvce-reports',
    storage_path      TEXT NOT NULL,
    filename          TEXT NOT NULL,
    total_students    INTEGER NOT NULL DEFAULT 0,
    summary_counts    JSONB NOT NULL DEFAULT '{}'::JSONB,
    report_version    INTEGER NOT NULL DEFAULT 1,
    generated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_excel_reports_storage_path UNIQUE (storage_path),
    CONSTRAINT chk_excel_reports_version CHECK (report_version >= 1),
    CONSTRAINT chk_excel_reports_total CHECK (total_students >= 0)
);

CREATE TABLE public.audit_logs (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    actor_type    TEXT NOT NULL,
    action        TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id   TEXT,
    capability_id TEXT,
    request_id    TEXT,
    outcome       TEXT NOT NULL,
    details       JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_audit_actor_type CHECK (actor_type IN ('user', 'agent', 'system')),
    CONSTRAINT chk_audit_outcome CHECK (outcome IN ('success', 'denied', 'failed', 'pending_approval'))
);

-- Indexes
CREATE INDEX idx_colleges_norm_trgm ON public.colleges USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX idx_college_aliases_college_id ON public.college_aliases (college_id);
CREATE INDEX idx_college_aliases_norm_trgm ON public.college_aliases USING GIN (normalized_alias gin_trgm_ops);
CREATE INDEX idx_uploaded_documents_user_created ON public.uploaded_documents (user_id, created_at DESC);
CREATE INDEX idx_uploaded_documents_user_checksum ON public.uploaded_documents (user_id, sha256_checksum);
CREATE INDEX idx_processing_jobs_user_status ON public.processing_jobs (user_id, status, created_at DESC);
CREATE INDEX idx_processing_jobs_document ON public.processing_jobs (document_id);
CREATE INDEX idx_students_user_doc ON public.students (user_id, document_id, source_row_number);
CREATE INDEX idx_students_user_norm_name ON public.students (user_id, normalized_name);
CREATE INDEX idx_students_name_trgm ON public.students USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX idx_students_college_id ON public.students (resolved_college_id);
CREATE INDEX idx_students_dup_group ON public.students (document_id, possible_duplicate_group_key)
    WHERE possible_duplicate_group_key IS NOT NULL;
CREATE INDEX idx_linkedin_profiles_user_name ON public.linkedin_profiles (user_id, normalized_name);
CREATE INDEX idx_linkedin_profiles_college_id ON public.linkedin_profiles (resolved_college_id);
CREATE INDEX idx_matches_user_decision ON public.student_profile_matches (user_id, matching_decision);
CREATE INDEX idx_matches_student_college ON public.student_profile_matches (student_id, college_match_status);
CREATE INDEX idx_matches_profile_id ON public.student_profile_matches (linkedin_profile_id);
CREATE INDEX idx_mutual_checks_match_time ON public.mutual_connection_checks (match_id, checked_at DESC);
CREATE INDEX idx_mutual_checks_user_status ON public.mutual_connection_checks (user_id, check_status);
CREATE INDEX idx_conn_req_user_status ON public.connection_requests (user_id, connection_status, updated_at DESC);
CREATE INDEX idx_conn_req_student ON public.connection_requests (student_id);
CREATE INDEX idx_conn_req_job ON public.connection_requests (processing_job_id);
CREATE INDEX idx_csh_conn_req_time ON public.connection_status_history (connection_request_id, created_at DESC);
CREATE INDEX idx_excel_reports_user_doc ON public.excel_reports (user_id, document_id, generated_at DESC);
CREATE INDEX idx_audit_logs_user_time ON public.audit_logs (user_id, created_at DESC);
CREATE INDEX idx_audit_logs_resource ON public.audit_logs (resource_type, resource_id);

-- Row Level Security (RLS)
ALTER TABLE public.colleges                  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.college_aliases           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles                  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_networking_settings  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.uploaded_documents        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.processing_jobs           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.students                  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.linkedin_profiles         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_profile_matches   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mutual_connection_checks  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.connection_requests       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.connection_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.excel_reports             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs                ENABLE ROW LEVEL SECURITY;

CREATE POLICY colleges_read_auth ON public.colleges FOR SELECT TO authenticated USING (is_active = TRUE);
CREATE POLICY college_aliases_read_auth ON public.college_aliases FOR SELECT TO authenticated USING (is_active = TRUE);
CREATE POLICY profiles_own_select ON public.profiles FOR SELECT TO authenticated USING (id = auth.uid());
CREATE POLICY profiles_own_update ON public.profiles FOR UPDATE TO authenticated USING (id = auth.uid()) WITH CHECK (id = auth.uid());
CREATE POLICY settings_own_all ON public.user_networking_settings FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY docs_own_all ON public.uploaded_documents FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY jobs_own_all ON public.processing_jobs FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY students_own_all ON public.students FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY li_profiles_own_all ON public.linkedin_profiles FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY matches_own_all ON public.student_profile_matches FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY mutual_checks_own_all ON public.mutual_connection_checks FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY conn_req_own_all ON public.connection_requests FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY conn_hist_own_select ON public.connection_status_history FOR SELECT TO authenticated USING (user_id = auth.uid());
CREATE POLICY reports_own_all ON public.excel_reports FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY audit_own_select ON public.audit_logs FOR SELECT TO authenticated USING (user_id = auth.uid());
"""
    )


def downgrade() -> None:
    op.execute(
        """
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
DROP TABLE IF EXISTS public.audit_logs CASCADE;
DROP TABLE IF EXISTS public.excel_reports CASCADE;
DROP TABLE IF EXISTS public.connection_status_history CASCADE;
DROP TABLE IF EXISTS public.connection_requests CASCADE;
DROP TABLE IF EXISTS public.mutual_connection_checks CASCADE;
DROP TABLE IF EXISTS public.student_profile_matches CASCADE;
DROP TABLE IF EXISTS public.linkedin_profiles CASCADE;
DROP TABLE IF EXISTS public.students CASCADE;
DROP TABLE IF EXISTS public.processing_jobs CASCADE;
DROP TABLE IF EXISTS public.uploaded_documents CASCADE;
DROP TABLE IF EXISTS public.user_networking_settings CASCADE;
DROP TABLE IF EXISTS public.profiles CASCADE;
DROP TABLE IF EXISTS public.college_aliases CASCADE;
DROP TABLE IF EXISTS public.colleges CASCADE;
DROP FUNCTION IF EXISTS public.enforce_college_first_on_connection();
DROP FUNCTION IF EXISTS public.handle_new_user();
DROP FUNCTION IF EXISTS public.set_updated_at();
"""
    )
