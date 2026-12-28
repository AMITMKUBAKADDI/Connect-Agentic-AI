# RVCE Connect AI — Master Architecture & Phase 0 Design Blueprint

> **Status:** Phase 0 Design Complete — **Awaiting Approval Before Implementation**
>
> **Scope:** Complete system architecture, frontend/backend architecture, LLM & tool-calling design, Dynamic UI Capability Registry, Entity Relationship Diagram (ERD), full PostgreSQL DDL (with college-first enforcement, idempotency, RLS & triggers), example SQL INSERTs & queries, API contract, security & LinkedIn safety model, free-tier deployment architecture, testing strategy, backend requirements, and phase-by-phase implementation roadmap.

---

## Table of Contents

1. [Project Overview & Core Invariants](#1-project-overview--core-invariants)
2. [Recommended Technology Stack & Justification](#2-recommended-technology-stack--justification)
3. [Overall System Architecture](#3-overall-system-architecture)
4. [Phase 1: Student Networking Architecture](#4-phase-1-student-networking-architecture)
5. [Phase 2: Agentic AI & Dynamic UI Automation Architecture](#5-phase-2-agentic-ai--dynamic-ui-automation-architecture)
6. [Database Design & Entity Relationship Diagram (ERD)](#6-database-design--entity-relationship-diagram-erd)
7. [Table-by-Table Explanation & Relationships](#7-table-by-table-explanation--relationships)
8. [Complete PostgreSQL DDL](#8-complete-postgresql-ddl)
9. [Indexing, Constraints, Idempotency & Duplicate-Name Handling](#9-indexing-constraints-idempotency--duplicate-name-handling)
10. [Example SQL INSERT Statements](#10-example-sql-insert-statements)
11. [Example SQL Queries (All 8 Required Queries)](#11-example-sql-queries-all-8-required-queries)
12. [Alembic Migration Strategy & Supabase Auth Mapping](#12-alembic-migration-strategy--supabase-auth-mapping)
13. [Student Matching Decision Flow (College-First)](#13-student-matching-decision-flow-college-first)
14. [Connection Request Workflow & All 12 Statuses](#14-connection-request-workflow--all-12-statuses)
15. [Excel Status-Report Design](#15-excel-status-report-design)
16. [Authentication, JWT & Authorization Architecture](#16-authentication-jwt--authorization-architecture)
17. [LangGraph State, Nodes & Tool-Calling Architecture](#17-langgraph-state-nodes--tool-calling-architecture)
18. [Dynamic Capability Registry & React Component Registry](#18-dynamic-capability-registry--react-component-registry)
19. [Complete REST API Endpoint Specification](#19-complete-rest-api-endpoint-specification)
20. [Frontend Architecture & Folder Structure](#20-frontend-architecture--folder-structure)
21. [Backend Architecture & Folder Structure](#21-backend-architecture--folder-structure)
22. [Security, Audit & LinkedIn Safety Design](#22-security-audit--linkedin-safety-design)
23. [Free-Tier Deployment Architecture & Realistic Limitations](#23-free-tier-deployment-architecture--realistic-limitations)
24. [Testing Strategy (Phase 1 & Phase 2)](#24-testing-strategy-phase-1--phase-2)
25. [Phase-by-Phase Implementation Roadmap](#25-phase-by-phase-implementation-roadmap)
26. [Environment Variable Templates & Backend Requirements](#26-environment-variable-templates--backend-requirements)
27. [Open Questions Requiring Your Confirmation](#27-open-questions-requiring-your-confirmation)

---

## 1. Project Overview & Core Invariants

**RVCE Connect AI** is an AI-powered student networking and intelligent UI automation platform built in two major phases:

- **Phase 1 (Student Networking System):** Authenticated placement PDF/Excel ingestion, normalization, **college-first identity verification**, configurable mutual-connection checks, duplicate-name disambiguation, safe human-in-the-loop/authorized-API connection tracking, and auditable Excel status reporting.
- **Phase 2 (Agentic AI & Dynamic UI Automation):** A LangSmith-style in-app assistant powered by Gemini + LangGraph with PostgreSQL-backed checkpointing, metadata-driven capability discovery, and a React Component Registry that dynamically navigates pages, switches tabs, and opens modals/drawers/forms without hardcoding one LLM tool per button.

### Non-Negotiable System Invariants

1. **College name is the mandatory Priority-1 matching criterion.** A name match can never override a college mismatch or unverified college. This is enforced in **service code AND inside PostgreSQL** via `CHECK` constraints and a `BEFORE INSERT/UPDATE` trigger.
2. **Student names are never globally unique.** Multiple students may share the exact same name (e.g., two `"Rahul Kumar"` entries). Every record is keyed by UUID + document row lineage.
3. **Never fabricate external results.** Connection status becomes `REQUEST_SENT` only with a verified provider reference or explicit user confirmation (`confirmed_by_user = TRUE`). Unavailable checks become `COLLEGE_UNVERIFIED`, `MUTUAL_CONNECTION_UNVERIFIED`, or `STATUS_UNVERIFIED`.
4. **No unauthorized LinkedIn scraping or browser automation.** No Playwright/Selenium click-bots, no cookies/passwords stored, no CAPTCHA/login bypassing.
5. **Strict user data isolation.** Every user-owned row is scoped by `user_id` derived exclusively from the verified Supabase JWT `sub` claim AND backed by PostgreSQL Row Level Security (RLS).
6. **Zero arbitrary code execution by the LLM.** The agent can only call registered, schema-validated, permission-checked capabilities and emit registered UI action payloads.
7. **Free-tier first.** No mandatory paid AWS, Redis, RabbitMQ, Kubernetes, vector database, or paid LLM subscriptions.

---

## 2. Recommended Technology Stack & Justification

| Layer | Technology | Justification & Key Notes |
|---|---|---|
| **Frontend** | React + TypeScript + Vite | Fast builds, strict typing across API contracts and UI action registries, zero SSR hosting complexity on Vercel Hobby. |
| **Styling & UI** | Tailwind CSS + shadcn/ui | Accessible Radix-based dialogs, drawers, tabs, and forms ideal for programmatic control via the React Component Registry. |
| **Routing** | React Router v6/v7 | Declarative route matching needed by the Dynamic UI Executor for same-route vs cross-route modal handling. |
| **Client/UI State** | Zustand | Lightweight global store holding active modals/drawers/tabs/panels, pending UI action queue, route-readiness signals, and agent chat panel state. |
| **Server State** | TanStack Query | Caching, pagination, retries (critical for Render cold starts), and targeted invalidation after mutations/agent actions. |
| **Forms & Validation** | React Hook Form + Zod | Schema-driven form validation; works directly with JSON Schema/Zod metadata for `DISPLAY_FORM` capabilities. |
| **HTTP Client** | Axios (with interceptors) | Clean Bearer JWT injection, 401 refresh handling, and cold-start retry/timeout messaging. |
| **Backend API** | Python 3.11+ + FastAPI | Async-ready, native Pydantic v2 validation, automatic OpenAPI docs, ideal ecosystem for document parsing and LangGraph. |
| **ORM & Migrations** | SQLAlchemy 2.x + Alembic | Clean repository/service layering, typed 2.0 mapped columns, reproducible schema migrations. |
| **PostgreSQL Driver** | `psycopg[binary,pool]` (Psycopg 3) | **Recommended refinement:** Using Psycopg 3 for both SQLAlchemy (`postgresql+psycopg://`) and `langgraph-checkpoint-postgres` avoids maintaining two drivers (`asyncpg` + `psycopg`). |
| **Document Extraction** | PyMuPDF + pdfplumber + openpyxl + xlrd | Deterministic, fast, zero-LLM cost for structured files. `xlrd` covers legacy `.xls`. **`pandas` is intentionally omitted in MVP** to stay safely within Render's 512 MB RAM ceiling. |
| **AI / Agent Layer** | `google-genai` + `langchain-google-genai` v4+ + LangGraph | Single modular agent graph with structured tool calling and `langgraph-checkpoint-postgres` v3.3+ persistence (`LANGGRAPH_STRICT_MSGPACK=true`). |
| **Database / Auth / Storage** | Supabase Free (PostgreSQL + Auth + Storage) | Provides managed Postgres 15+, email-based auth with verification/reset, JWTs, private object storage, and RLS in one free tier. |
| **JWT Verification** | `PyJWT[crypto]` | Validates signature (both legacy HS256 secret and modern Supabase ES256/RS256 JWKS), `iss`, `aud`, and `exp`. |
| **Rate Limiting** | `slowapi` (in-memory MVP) | Protects auth-adjacent and LLM endpoints without requiring paid Redis. |
| **Capability Discovery** | PostgreSQL `pg_trgm` GIN + keyword array matching | Zero-cost fuzzy/semantic-lite capability discovery and duplicate-name matching inside Postgres without a paid vector DB. |
| **Testing** | Pytest + httpx + Vitest + Playwright (E2E UI tests only) | Deterministic offline testing (stub LLM in Phase 2). Playwright is **strictly** for testing our own React app, never LinkedIn. |

---

## 3. Overall System Architecture

![Overall System Architecture — RVCE Connect AI](docs/diagrams/01-overall-system-architecture.svg)

> *Open the standalone vector diagram: [`docs/diagrams/01-overall-system-architecture.svg`](docs/diagrams/01-overall-system-architecture.svg) — or press **`Ctrl+Shift+V`** in the IDE to view all diagrams rendered inline in Markdown Preview.*

```text
┌─────────────────────────────────────────────┐       ┌──────────────────────────────────┐
│  USER BROWSER  (Vercel Hobby Static SPA)    │       │  EXTERNAL APIs (Optional/Safe)   │
│  ┌───────────┐  ┌──────────┐  ┌──────────┐  │       │  ┌─────────────┐ ┌────────────┐  │
│  │ React SPA │◄─► Zustand  │◄─► TanStack │  │       │  │   Gemini    │ │  LinkedIn  │  │
│  │ Vite + TS │  │+Registry │  │ + Axios  │  │       │  │ (LLM / PDF) │ │ (API / HIL)│  │
│  └─────┬─────┘  └──────────┘  └────┬─────┘  │       │  └──────▲──────┘ └─────▲──────┘  │
└────────┼───────────────────────────┼────────┘       └─────────┼──────────────┼─────────┘
         │ Sign up / Login / Reset   │ HTTPS + Bearer JWT       │ Tool Calls   │ Provider
         │                           ▼                          │ / Fallback   │ Interface
         │         ┌─────────────────────────────────────────┐  │              │
         │         │ RENDER FREE WEB SERVICE (FastAPI)       │  │              │
         │         │ ┌──────────────┐   ┌─────────────────┐  │  │              │
         │         │ │ JWT Auth MW  │──►│ FastAPI Routers │  │  │              │
         │         │ │ PyJWT + JWKS │   │   (/api/v1/*)   │  │  │              │
         │         │ └──────────────┘   └────┬───────┬────┘  │  │              │
         │         │                         ▼       ▼       │  │              │
         │         │  ┌──────────────────────┐ ┌───────────┐ │  │              │
         │         │  │ Phase 1 Services     │ │ Phase 2   ├─┼──┘              │
         │         │  │ Extract / Normalize  │ │ LangGraph │ │                 │
         │         │  │ College-First Match  │ │ 3 Tools + │ │                 │
         │         │  │ Excel Reporter       ├─┼─Policy    │ │                 │
         │         │  └──────────┬───────────┘ └─────┬─────┘ │                 │
         │         └─────────────┼───────────────────┼───────┘                 │
         │                       │                   │                         │
         │     ┌─────────────────▼───────────────────▼────────────────────┐    │
         └────►│ SUPABASE FREE TIER                                       │    │
               │ • Supabase Auth    (Email verify, Login, Reset, JWT)     │    │
               │ • Supabase Storage (Private: rvce-documents, -reports)   │    │
               │ • PostgreSQL 15+   (19 Tables + RLS + pg_trgm +          │    │
               │                     LangGraph Checkpointer Tables)       │    │
               └──────────────────────────────────────────────────────────┘    │
                 (Phase 1 connects to LinkedIn ONLY via Provider Interface) ───┘
```

---

## 4. Phase 1: Student Networking Architecture

Phase 1 separates concerns into strict layers: **Router -> Service -> Domain Engine -> Repository -> Database/Storage**. Route handlers contain zero business logic.

![Phase 1 Student Networking Pipeline](docs/diagrams/02-phase1-networking-pipeline.svg)

> *Open the standalone vector diagram: [`docs/diagrams/02-phase1-networking-pipeline.svg`](docs/diagrams/02-phase1-networking-pipeline.svg)*

```text
  [1. Upload] ──► [2. Validate] ──► [3. Store Raw] ──► [4. Job Record] ──► [5. Extract]
  PDF/.xlsx/.xls  MIME/ext/<=10MB   Supabase Storage   processing_jobs     PyMuPDF / pdfplumber
                  SHA-256 hash      (private bucket)   idempotency_key     openpyxl / xlrd
                                                                           (Gemini fallback only)
                                                                                 │
                                                                                 ▼
  [10. Report] ◄── [9. Match] ◄──── [8. Persist] ◄──── [7. Review UI] ◄─── [6. Normalize]
  4-sheet .xlsx    P1: College      students table     Fix/Approve/Reject  Name + College norm
  Keep orig cols   P2: Mutual       raw_row_data kept  Zero silent drops   college_aliases lookup
  + 16 audit cols  P3: Signals      No unique name                         Flag duplicate names
```

### Key Architectural Decisions for Phase 1

1. **Deterministic-first extraction:** Straightforward Excel files and structured PDF tables never touch Gemini. Gemini is invoked *only* when heuristics detect unstructured/unreadable placement text and the user opts in or the confidence threshold flags ambiguity.
2. **Recoverable job design (no paid workers):** Because Render Free has no always-on Celery/Redis workers, `processing_jobs` tracks `status`, `attempt_count`, `heartbeat_at`, `idempotency_key`, and per-row progress in PostgreSQL. For the initial 20-record batches, FastAPI executes jobs inline/via `BackgroundTasks` with synchronous fallback and idempotent resume support.
3. **LinkedIn Provider Abstraction (`LinkedInProvider` ABC):**
   - `AuthorizedLinkedInAPIProvider`: plug-in implementation for when/if official API access and scopes are approved.
   - `HumanInTheLoopProvider` (default MVP): accepts user-provided/CSV/form candidate profile URLs & verified attributes, validates college & mutual connections from authorized/user-supplied evidence, prepares actionable links + personalized message drafts, and marks `REQUEST_SENT` **only** after explicit user confirmation.
   - `MockTestProvider` (tests only): deterministic fixtures for pytest; never enabled in production (`ENV != test`).

---

## 5. Phase 2: Agentic AI & Dynamic UI Automation Architecture

![Phase 2 Agentic AI & Dynamic UI Architecture](docs/diagrams/03-phase2-agentic-ui-architecture.svg)

> *Open the standalone vector diagram: [`docs/diagrams/03-phase2-agentic-ui-architecture.svg`](docs/diagrams/03-phase2-agentic-ui-architecture.svg)*

```text
User Natural-Language Message (+ current_page, current_module, thread_id)
  │
  ▼
POST /api/v1/agent/chat ──► Verify JWT (sub) & Thread Ownership
  │
  ▼
┌─────────────────── LANGGRAPH SINGLE-AGENT STATEGRAPH (8 NODES) ───────────────────┐
│                                                                                   │
│  [1. context_init] ─► [2. intent_classify] ─► [3. discover_caps] ─► [4. select]   │
│                                                    (pg_trgm)        (JSON Schema) │
│                                                                          │        │
│                                                                          ▼        │
│  [8. response_gen] ◄─ [7. build_ui_action] ◄─ [6. execute_cap] ◄─ [5. policy_gate]│
│   (audit_log write)    (NAVIGATE/OPEN_MODAL)   (handler / skip)   (re-check perms)│
│         ▲                                                                │ ▲      │
│         │ (Denied / Invalid)                                             ▼ │      │
│         └────────────────────────────────────────────── [Human Approval Pause]    │
│                                                          agent_pending_approvals  │
└───────────────┬─────────────────────────────────────────┬─────────────────────────┘
                ▼                                         ▼
  AsyncPostgresSaver Checkpoints            capabilities & capability_versions
  (Supabase PostgreSQL, 30-day TTL)         (Dynamic Registry + 3 generic tools)
                │
                ▼
  JSON Response: { message, ui_actions[], pending_approval?, audit_id }
                │
                ▼
  Frontend UIActionExecutor (Zustand + React Component Registry)
  • Same route?  Execute modal/tab directly (no navigation!)
  • Diff route?  Navigate -> Wait page ready -> Execute queued action
```

---

## 6. Database Design & Entity Relationship Diagram (ERD)

![Complete PostgreSQL Entity Relationship Diagram (ERD)](docs/diagrams/04-database-erd.svg)

> *Open the standalone vector diagram: [`docs/diagrams/04-database-erd.svg`](docs/diagrams/04-database-erd.svg)*

```text
IDENTITY & COLLEGES            INGESTION & STUDENTS          MATCHING & CONNECTIONS            REPORTS & AUDIT
───────────────────            ────────────────────          ──────────────────────            ───────────────
auth.users (Supabase)          uploaded_documents            linkedin_profiles                 connection_status_history
   │ 1:1                         │ 1:N                         │ 1:N                             ▲ 1:N
   ▼                             ▼                             ▼                                 │
profiles ◄──1:1──► user_       processing_jobs               student_profile_matches ──► connection_requests
   │               settings      │ 1:N                         │   (CHECK: ELIGIBLE =>           (12 statuses + trigger)
   │                             ▼                             │    college MATCHED)
colleges ──1:N──► college_     students (NO unique name!)      ▼                               excel_reports
   │              aliases        ▲  (UQ: doc_id + row_num)   mutual_connection_checks            (from doc + job)
   └─► resolves colleges for profiles, students, linkedin_profiles                             audit_logs (immutable)

PHASE 2 (DYNAMIC CAPABILITY REGISTRY & AGENT STATE)
───────────────────────────────────────────────────
capabilities ──1:N──► capability_versions         agent_conversations (id = thread_id)
     │                                               │ 1:N                    │ 1:N
     └───────────────► agent_pending_approvals ◄─────┘                        ▼
                                                                       agent_messages
Auto-managed by AsyncPostgresSaver: checkpoints | checkpoint_blobs | checkpoint_writes | checkpoint_migrations
```

---

## 7. Table-by-Table Explanation & Relationships

| # | Table | Purpose | Key Design Decisions |
|---|---|---|---|
| 1 | `profiles` | Application user profile linked 1:1 to `auth.users(id)`. | Populated automatically via `AFTER INSERT` trigger on `auth.users`. Holds `role` (`student`, `admin`), optional `college_id`, and `display_name`. |
| 2 | `user_networking_settings` | Stores each user's configurable mutual-connection rule & defaults. | `mutual_rule_type` defaults to `'UNCONFIGURED'` and `min_mutual_connections` is **nullable** so no arbitrary threshold is ever invented. |
| 3 | `colleges` | Master canonical college directory (e.g., `RV College of Engineering`). | `normalized_name` is `UNIQUE`. Verified canonical names power Priority-1 matching. |
| 4 | `college_aliases` | Approved variations/abbreviations mapping to a canonical `colleges.id`. | E.g. `"RVCE"`, `"R.V. College of Engineering"`, `"RVCE Bengaluru"`. `normalized_alias` is `UNIQUE` so an alias cannot ambiguously point to two colleges. |
| 5 | `uploaded_documents` | Metadata and lineage for uploaded placement PDF / `.xlsx` / `.xls` files. | Original binary lives in private Supabase Storage (`storage_path UNIQUE`). Stores `original_headers` JSONB and `sha256_checksum` to detect re-uploads. |
| 6 | `processing_jobs` | Batch job progress, retry tracking, idempotency, and error capture. | Recoverable on Render free tier without Redis. `config_snapshot` captures the exact mutual-connection rule used during that run. |
| 7 | `students` | Extracted student placement records from an uploaded document. | Preserves both `original_*` and `normalized_*` values plus full `raw_row_data` JSONB. **No unique constraint on student name.** Uniqueness is `(document_id, source_row_number)`. |
| 8 | `linkedin_profiles` | Candidate profile records from an authorized API or user-provided input. | Never stores passwords or cookies. Tracks `provider_type` (`authorized_api`, `user_provided`, `manual_import`), original & normalized college, and `raw_evidence`. |
| 9 | `student_profile_matches` | Identity-matching evaluation per `(student, candidate)` pair. | Separates **identity matching** from connection status. Stores `college_match_status`, `college_match_method`, `college_match_evidence`, `secondary_signals`, and `matching_decision`. DB `CHECK` blocks `ELIGIBLE` unless `college_match_status = 'MATCHED'`. |
| 10 | `mutual_connection_checks` | Append-only history of Priority-2 mutual-connection verification checks. | Stores `check_status`, `mutual_count`, `configured_rule_type`, `configured_threshold`, `data_source`, and `evidence`. Never fakes `PASSED` when `data_source = 'unavailable'`. |
| 11 | `connection_requests` | Tracks the actual connection workflow and all 12 Scenario-3 statuses. | DB `CHECK` blocks `REQUEST_SENT` without `confirmed_by_user = TRUE` or `provider_reference_id`. Partial unique index blocks duplicate active/sent requests for the same `(user_id, linkedin_profile_id)`. |
| 12 | `connection_status_history` | Immutable append-only log of every connection status transition. | Enables complete audit timelines (`previous_status` -> `new_status`, reason, actor) without parsing large generic audit payloads. |
| 13 | `excel_reports` | Metadata and storage pointers for generated downloadable Excel status reports. | Linked to both `uploaded_documents` and `processing_jobs` with `report_version` and `summary_counts` JSONB. |
| 14 | `capabilities` | Central metadata-driven Dynamic UI & API Capability Registry (Phase 2). | Stores `capability_id`, `module`, `page`, `route_path`, `action_type`, `target`, `input_schema`, `required_permissions`, `requires_confirmation`, `version`, and `component_id`. |
| 15 | `capability_versions` | Versioned snapshots of capability schemas. | Keeps frontend Component Registry and backend Capability Registry in sync and catches version mismatches cleanly. |
| 16 | `agent_conversations` | User-scoped AI chat threads (`id` = LangGraph `thread_id`). | Isolates agent conversations per user and records `last_page`/`last_module` context. |
| 17 | `agent_messages` | Rendered chat transcript for UI loading & search. | Kept separate from LangGraph internal msgpack checkpoints so conversation history queries stay fast and clean. |
| 18 | `agent_pending_approvals` | Tracks sensitive actions paused for human confirmation. | Links `conversation_id`, `capability_id`, and LangGraph `checkpoint_id` with expiration timestamps. |
| 19 | `audit_logs` | System-wide immutable security & action audit log (Phase 1 + Phase 2). | Captures user/agent/system actions, capability execution outcomes, denials, and request correlation IDs. |
| *Auto* | `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` | LangGraph PostgreSQL Checkpointer tables (Phase 2). | Created and managed by `langgraph-checkpoint-postgres` (`AsyncPostgresSaver.setup()`). Ignored by Alembic autogenerate. |

### Primary-Key & Foreign-Key Delete Policy Summary

- **User-owned trees (`ON DELETE CASCADE`):** Deleting a user's `uploaded_documents` cascades to its `students` and `excel_reports`; deleting `profiles` cascades to user-owned operational rows.
- **Master reference tables (`ON DELETE RESTRICT` / `SET NULL`):** Deleting a `colleges` row is blocked if `college_aliases` exist (or set to `NULL` on `students`/`linkedin_profiles`/`profiles` to preserve historical placement records while requiring re-resolution).
- **Audit traceability (`ON DELETE SET NULL`):** `audit_logs.user_id` and `audit_logs.capability_id` use `SET NULL` so audit trails remain intact even if referenced entities are later removed.

---

## 8. Complete PostgreSQL DDL

> Executed in order against Supabase PostgreSQL 15+ (where `auth.users` exists). For standalone local Postgres tests without Supabase Auth, create a stub `auth` schema with `auth.users(id uuid PRIMARY KEY, email text)` and `auth.uid()` function before running.

```sql
-- =============================================================================
-- RVCE CONNECT AI — COMPLETE POSTGRESQL DDL (PHASE 1 + PHASE 2)
-- Target: Supabase PostgreSQL 15+
-- =============================================================================

-- 0. Extensions
CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pg_trgm;    -- Fast fuzzy name/college/capability search

-- 1. Utility trigger function: auto-maintain updated_at timestamps
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- =============================================================================
-- 2. COLLEGE MASTER & ALIAS TABLES (Priority-1 Matching Foundation)
-- =============================================================================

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

-- =============================================================================
-- 3. USER PROFILES & SETTINGS (1:1 Mapping with Supabase auth.users)
-- =============================================================================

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
    -- Do not allow MINIMUM_COUNT without an explicit user-chosen threshold
    CONSTRAINT chk_mutual_threshold_consistency CHECK (
        (mutual_rule_type = 'MINIMUM_COUNT' AND min_mutual_connections IS NOT NULL AND min_mutual_connections >= 1)
        OR (mutual_rule_type <> 'MINIMUM_COUNT' AND (min_mutual_connections IS NULL OR min_mutual_connections >= 0))
    )
);

CREATE TRIGGER trg_user_networking_settings_updated_at
    BEFORE UPDATE ON public.user_networking_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Auto-create profile & default settings row when a user signs up via Supabase Auth
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, full_name)
    VALUES (
        NEW.id,
        NEW.email,
        COALESCE(NEW.raw_user_meta_data ->> 'full_name', '')
    )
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

-- =============================================================================
-- 4. DOCUMENTS & PROCESSING JOBS (Idempotent, Recoverable Batch Execution)
-- =============================================================================

CREATE TABLE public.uploaded_documents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    storage_bucket      TEXT NOT NULL DEFAULT 'rvce-documents',
    storage_path        TEXT NOT NULL,
    original_filename   TEXT NOT NULL,
    file_extension      TEXT NOT NULL,
    mime_type           TEXT NOT NULL,
    file_size_bytes     BIGINT NOT NULL,
    sha256_checksum     TEXT NOT NULL,
    original_headers    JSONB NOT NULL DEFAULT '[]'::JSONB,
    processing_status   TEXT NOT NULL DEFAULT 'UPLOADED',
    total_rows_detected INTEGER NOT NULL DEFAULT 0,
    valid_rows_count    INTEGER NOT NULL DEFAULT 0,
    invalid_rows_count  INTEGER NOT NULL DEFAULT 0,
    duplicate_rows_count INTEGER NOT NULL DEFAULT 0,
    error_summary       JSONB NOT NULL DEFAULT '[]'::JSONB,
    uploaded_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_uploaded_documents_storage_path UNIQUE (storage_path),
    CONSTRAINT chk_uploaded_documents_ext CHECK (file_extension IN ('pdf', 'xlsx', 'xls')),
    CONSTRAINT chk_uploaded_documents_size CHECK (file_size_bytes > 0 AND file_size_bytes <= 10485760), -- 10 MB cap
    CONSTRAINT chk_uploaded_documents_status CHECK (
        processing_status IN (
            'UPLOADED', 'EXTRACTING', 'REVIEW_REQUIRED',
            'APPROVED', 'PROCESSING', 'COMPLETED',
            'COMPLETED_WITH_ERRORS', 'FAILED'
        )
    ),
    CONSTRAINT chk_uploaded_documents_counts CHECK (
        total_rows_detected >= 0
        AND valid_rows_count >= 0
        AND invalid_rows_count >= 0
        AND duplicate_rows_count >= 0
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

-- =============================================================================
-- 5. EXTRACTED STUDENTS (Duplicate Names Explicitly Allowed!)
-- =============================================================================

CREATE TABLE public.students (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                     UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    document_id                 UUID NOT NULL REFERENCES public.uploaded_documents(id) ON DELETE CASCADE,
    source_row_number           INTEGER NOT NULL,
    original_name               TEXT NOT NULL,
    normalized_name             TEXT NOT NULL,
    original_college_name       TEXT,
    normalized_college_name     TEXT,
    resolved_college_id         UUID REFERENCES public.colleges(id) ON DELETE SET NULL,
    branch                      TEXT,
    graduation_year             INTEGER,
    company_name                TEXT,
    job_title                   TEXT,
    source_email                TEXT,
    source_linkedin_url         TEXT,
    raw_row_data                JSONB NOT NULL DEFAULT '{}'::JSONB,
    extraction_method           TEXT NOT NULL,
    validation_status           TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    validation_errors           JSONB NOT NULL DEFAULT '[]'::JSONB,
    possible_duplicate_group_key TEXT,
    is_duplicate_flagged        BOOLEAN NOT NULL DEFAULT FALSE,
    user_approved               BOOLEAN NOT NULL DEFAULT FALSE,
    approved_at                 TIMESTAMPTZ,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Uniqueness is by document + row number, NEVER by student name!
    CONSTRAINT uq_students_doc_row UNIQUE (document_id, source_row_number),
    CONSTRAINT chk_students_row_positive CHECK (source_row_number >= 1),
    CONSTRAINT chk_students_name_nonempty CHECK (LENGTH(BTRIM(original_name)) > 0),
    CONSTRAINT chk_students_grad_year CHECK (
        graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040
    ),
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

-- =============================================================================
-- 6. CANDIDATE LINKEDIN PROFILES (Authorized API or User-Provided Only)
-- =============================================================================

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
    CONSTRAINT chk_linkedin_grad_year CHECK (
        graduation_year IS NULL OR graduation_year BETWEEN 1960 AND 2040
    ),
    CONSTRAINT chk_linkedin_identifier_present CHECK (
        external_profile_id IS NOT NULL OR canonical_profile_url IS NOT NULL OR LENGTH(BTRIM(full_name)) > 0
    )
);

-- Deduplicate same verified profile per user without forbidding same-name profiles
CREATE UNIQUE INDEX uq_linkedin_profiles_user_canonical_url
    ON public.linkedin_profiles (user_id, canonical_profile_url)
    WHERE canonical_profile_url IS NOT NULL;

CREATE UNIQUE INDEX uq_linkedin_profiles_user_ext_id
    ON public.linkedin_profiles (user_id, provider_type, external_profile_id)
    WHERE external_profile_id IS NOT NULL;

CREATE TRIGGER trg_linkedin_profiles_updated_at
    BEFORE UPDATE ON public.linkedin_profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- =============================================================================
-- 7. STUDENT-TO-PROFILE MATCHES (College-First Priority Enforced in DB!)
-- =============================================================================

CREATE TABLE public.student_profile_matches (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    student_id              UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    linkedin_profile_id     UUID REFERENCES public.linkedin_profiles(id) ON DELETE SET NULL,
    processing_job_id       UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    is_primary_candidate    BOOLEAN NOT NULL DEFAULT FALSE,

    -- Priority 1: Mandatory college validation
    college_match_status    TEXT NOT NULL DEFAULT 'NOT_EVALUATED',
    college_match_method    TEXT NOT NULL DEFAULT 'NONE',
    college_match_evidence  JSONB NOT NULL DEFAULT '{}'::JSONB,

    -- Priority 3: Secondary identity evidence (never overrides college mismatch)
    secondary_signals       JSONB NOT NULL DEFAULT '{}'::JSONB,

    -- Overall identity matching decision (separate from connection status!)
    matching_decision       TEXT NOT NULL,
    decision_reason         TEXT,

    -- Human-in-the-loop review
    user_review_status      TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    reviewed_by             UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    reviewed_at             TIMESTAMPTZ,

    evaluated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_college_match_status CHECK (
        college_match_status IN ('MATCHED', 'COLLEGE_MISMATCH', 'COLLEGE_UNVERIFIED', 'NOT_EVALUATED')
    ),
    CONSTRAINT chk_college_match_method CHECK (
        college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED', 'NONE', 'UNAVAILABLE')
    ),
    CONSTRAINT chk_matching_decision CHECK (
        matching_decision IN (
            'ELIGIBLE',
            'USER_NOT_FOUND',
            'COLLEGE_MISMATCH',
            'COLLEGE_UNVERIFIED',
            'MUTUAL_CONNECTION_FAILED',
            'MUTUAL_CONNECTION_UNVERIFIED',
            'MANUAL_REVIEW_REQUIRED',
            'SKIPPED'
        )
    ),
    CONSTRAINT chk_user_review_status CHECK (
        user_review_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')
    ),
    -- CRITICAL DB-LEVEL INVARIANT #1: Never mark ELIGIBLE unless college MATCHED
    CONSTRAINT chk_eligible_requires_college_match CHECK (
        matching_decision <> 'ELIGIBLE' OR college_match_status = 'MATCHED'
    ),
    -- CRITICAL DB-LEVEL INVARIANT #2: MATCHED must cite an authorized method
    CONSTRAINT chk_college_matched_requires_method CHECK (
        college_match_status <> 'MATCHED'
        OR college_match_method IN ('EXACT_NORMALIZED', 'ALIAS_EXACT', 'MANUAL_CONFIRMED')
    ),
    -- CRITICAL DB-LEVEL INVARIANT #3: USER_NOT_FOUND must not attach a profile
    CONSTRAINT chk_user_not_found_no_profile CHECK (
        matching_decision <> 'USER_NOT_FOUND' OR linkedin_profile_id IS NULL
    )
);

-- Idempotent matching: one match row per (student, candidate profile)
CREATE UNIQUE INDEX uq_match_student_profile
    ON public.student_profile_matches (student_id, linkedin_profile_id)
    WHERE linkedin_profile_id IS NOT NULL;

-- Only one USER_NOT_FOUND placeholder per student
CREATE UNIQUE INDEX uq_match_student_not_found
    ON public.student_profile_matches (student_id)
    WHERE linkedin_profile_id IS NULL AND matching_decision = 'USER_NOT_FOUND';

CREATE TRIGGER trg_student_profile_matches_updated_at
    BEFORE UPDATE ON public.student_profile_matches
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- =============================================================================
-- 8. MUTUAL CONNECTION CHECKS (Priority-2 Validation, Append-Only History)
-- =============================================================================

CREATE TABLE public.mutual_connection_checks (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    match_id                UUID NOT NULL REFERENCES public.student_profile_matches(id) ON DELETE CASCADE,
    linkedin_profile_id     UUID NOT NULL REFERENCES public.linkedin_profiles(id) ON DELETE CASCADE,
    check_status            TEXT NOT NULL,
    mutual_count            INTEGER,
    configured_rule_type    TEXT NOT NULL,
    configured_threshold    INTEGER,
    data_source             TEXT NOT NULL,
    evidence                JSONB NOT NULL DEFAULT '{}'::JSONB,
    checked_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_mutual_check_status CHECK (
        check_status IN ('PASSED', 'MUTUAL_CONNECTION_FAILED', 'MUTUAL_CONNECTION_UNVERIFIED')
    ),
    CONSTRAINT chk_mutual_count_nonneg CHECK (mutual_count IS NULL OR mutual_count >= 0),
    CONSTRAINT chk_mutual_threshold_nonneg CHECK (configured_threshold IS NULL OR configured_threshold >= 0),
    CONSTRAINT chk_mutual_data_source CHECK (
        data_source IN ('authorized_api', 'user_declared', 'manual_verified', 'unavailable')
    ),
    -- Never claim PASSED when data source is unavailable
    CONSTRAINT chk_mutual_passed_requires_source CHECK (
        check_status <> 'PASSED' OR data_source <> 'unavailable'
    ),
    -- If rule is MINIMUM_COUNT and PASSED, count must satisfy threshold
    CONSTRAINT chk_mutual_min_count_enforced CHECK (
        NOT (configured_rule_type = 'MINIMUM_COUNT' AND check_status = 'PASSED')
        OR (mutual_count IS NOT NULL AND configured_threshold IS NOT NULL AND mutual_count >= configured_threshold)
    )
);

-- =============================================================================
-- 9. CONNECTION REQUESTS & IMMUTABLE STATUS HISTORY (All 12 Scenario-3 Statuses)
-- =============================================================================

CREATE TABLE public.connection_requests (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                     UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    student_id                  UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    match_id                    UUID REFERENCES public.student_profile_matches(id) ON DELETE SET NULL,
    linkedin_profile_id         UUID REFERENCES public.linkedin_profiles(id) ON DELETE SET NULL,
    processing_job_id           UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    idempotency_key             TEXT NOT NULL,

    -- Existing connection check (Scenario 1)
    existing_connection_status  TEXT NOT NULL DEFAULT 'NOT_CHECKED',

    -- Final / current workflow status (Scenario 3 — ALL 12 statuses)
    connection_status           TEXT NOT NULL,

    action_mode                 TEXT NOT NULL DEFAULT 'human_in_the_loop',
    provider_reference_id       TEXT,
    message_draft               TEXT,
    confirmed_by_user           BOOLEAN NOT NULL DEFAULT FALSE,
    confirmed_at                TIMESTAMPTZ,
    sent_at                     TIMESTAMPTZ,
    skip_or_failure_reason      TEXT,
    evidence                    JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_connection_requests_user_idem UNIQUE (user_id, idempotency_key),
    CONSTRAINT chk_existing_conn_status CHECK (
        existing_connection_status IN ('CONNECTED', 'NOT_CONNECTED', 'STATUS_UNVERIFIED', 'NOT_CHECKED')
    ),
    CONSTRAINT chk_connection_status CHECK (
        connection_status IN (
            'REQUEST_SENT',
            'ALREADY_CONNECTED',
            'USER_NOT_FOUND',
            'COLLEGE_MISMATCH',
            'COLLEGE_UNVERIFIED',
            'MUTUAL_CONNECTION_FAILED',
            'MUTUAL_CONNECTION_UNVERIFIED',
            'SKIPPED',
            'REQUEST_PENDING',
            'REQUEST_FAILED',
            'STATUS_UNVERIFIED',
            'MANUAL_REVIEW_REQUIRED'
        )
    ),
    CONSTRAINT chk_connection_action_mode CHECK (
        action_mode IN ('authorized_api', 'human_in_the_loop', 'none')
    ),
    -- CRITICAL DB-LEVEL INVARIANT #4: Never claim REQUEST_SENT without proof
    CONSTRAINT chk_request_sent_verified CHECK (
        connection_status <> 'REQUEST_SENT'
        OR (
            (confirmed_by_user = TRUE OR provider_reference_id IS NOT NULL)
            AND sent_at IS NOT NULL
        )
    ),
    -- CRITICAL DB-LEVEL INVARIANT #5: ALREADY_CONNECTED aligns with existing status
    CONSTRAINT chk_already_connected_consistent CHECK (
        connection_status <> 'ALREADY_CONNECTED'
        OR existing_connection_status = 'CONNECTED'
    )
);

-- Prevent duplicate active/sent/connected workflows for the SAME user + verified profile
-- (even across different uploaded Excel/PDF batches!)
CREATE UNIQUE INDEX uq_conn_user_profile_active
    ON public.connection_requests (user_id, linkedin_profile_id)
    WHERE linkedin_profile_id IS NOT NULL
      AND connection_status IN ('ALREADY_CONNECTED', 'REQUEST_PENDING', 'REQUEST_SENT');

-- Prevent duplicate workflow rows for the exact same (user, student, match) pair
CREATE UNIQUE INDEX uq_conn_user_student_match
    ON public.connection_requests (user_id, student_id, match_id)
    WHERE match_id IS NOT NULL;

CREATE TRIGGER trg_connection_requests_updated_at
    BEFORE UPDATE ON public.connection_requests
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Defense-in-depth trigger: block REQUEST_PENDING / REQUEST_SENT / REQUEST_FAILED
-- unless the referenced student_profile_matches row passed college matching!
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

-- =============================================================================
-- 10. EXCEL REPORTS (Auditable Exports Tied to Original Upload)
-- =============================================================================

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

-- =============================================================================
-- 11. PHASE 2: DYNAMIC CAPABILITY REGISTRY & AGENT TABLES
-- =============================================================================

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
    input_schema          JSONB NOT NULL DEFAULT '{"type":"object","properties":{},"additionalProperties":false}'::JSONB,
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

CREATE TABLE public.agent_conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(), -- Also used as LangGraph thread_id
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

-- =============================================================================
-- 12. AUDIT LOGS (Immutable Trail for Phase 1 & Phase 2 Actions)
-- =============================================================================

CREATE TABLE public.audit_logs (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    actor_type    TEXT NOT NULL,
    action        TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id   TEXT,
    capability_id TEXT REFERENCES public.capabilities(capability_id) ON DELETE SET NULL,
    request_id    TEXT,
    outcome       TEXT NOT NULL,
    details       JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_audit_actor_type CHECK (actor_type IN ('user', 'agent', 'system')),
    CONSTRAINT chk_audit_outcome CHECK (outcome IN ('success', 'denied', 'failed', 'pending_approval'))
);

-- =============================================================================
-- 13. INDEXES (Performance, Fuzzy Matching & Pagination)
-- =============================================================================

-- Colleges & Aliases
CREATE INDEX idx_colleges_norm_trgm ON public.colleges USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX idx_college_aliases_college_id ON public.college_aliases (college_id);
CREATE INDEX idx_college_aliases_norm_trgm ON public.college_aliases USING GIN (normalized_alias gin_trgm_ops);

-- Documents & Jobs
CREATE INDEX idx_uploaded_documents_user_created ON public.uploaded_documents (user_id, created_at DESC);
CREATE INDEX idx_uploaded_documents_user_checksum ON public.uploaded_documents (user_id, sha256_checksum);
CREATE INDEX idx_processing_jobs_user_status ON public.processing_jobs (user_id, status, created_at DESC);
CREATE INDEX idx_processing_jobs_document ON public.processing_jobs (document_id);

-- Students (duplicate-name lookup + pagination)
CREATE INDEX idx_students_user_doc ON public.students (user_id, document_id, source_row_number);
CREATE INDEX idx_students_user_norm_name ON public.students (user_id, normalized_name);
CREATE INDEX idx_students_name_trgm ON public.students USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX idx_students_college_id ON public.students (resolved_college_id);
CREATE INDEX idx_students_dup_group ON public.students (document_id, possible_duplicate_group_key)
    WHERE possible_duplicate_group_key IS NOT NULL;

-- LinkedIn Profiles
CREATE INDEX idx_linkedin_profiles_user_name ON public.linkedin_profiles (user_id, normalized_name);
CREATE INDEX idx_linkedin_profiles_college_id ON public.linkedin_profiles (resolved_college_id);

-- Matches & Mutual Checks
CREATE INDEX idx_matches_user_decision ON public.student_profile_matches (user_id, matching_decision);
CREATE INDEX idx_matches_student_college ON public.student_profile_matches (student_id, college_match_status);
CREATE INDEX idx_matches_profile_id ON public.student_profile_matches (linkedin_profile_id);
CREATE INDEX idx_mutual_checks_match_time ON public.mutual_connection_checks (match_id, checked_at DESC);
CREATE INDEX idx_mutual_checks_user_status ON public.mutual_connection_checks (user_id, check_status);

-- Connection Requests & History
CREATE INDEX idx_conn_req_user_status ON public.connection_requests (user_id, connection_status, updated_at DESC);
CREATE INDEX idx_conn_req_student ON public.connection_requests (student_id);
CREATE INDEX idx_conn_req_job ON public.connection_requests (processing_job_id);
CREATE INDEX idx_csh_conn_req_time ON public.connection_status_history (connection_request_id, created_at DESC);

-- Excel Reports
CREATE INDEX idx_excel_reports_user_doc ON public.excel_reports (user_id, document_id, generated_at DESC);

-- Phase 2 Capabilities & Agent
CREATE INDEX idx_capabilities_active_module_page ON public.capabilities (module, page) WHERE status = 'active';
CREATE INDEX idx_capabilities_keywords_gin ON public.capabilities USING GIN (keywords);
CREATE INDEX idx_capabilities_desc_trgm ON public.capabilities USING GIN (description gin_trgm_ops);
CREATE INDEX idx_agent_conv_user_last_msg ON public.agent_conversations (user_id, last_message_at DESC);
CREATE INDEX idx_agent_msg_conv_created ON public.agent_messages (conversation_id, created_at ASC);
CREATE INDEX idx_agent_approvals_user_pending ON public.agent_pending_approvals (user_id, status, expires_at)
    WHERE status = 'pending';

-- Audit Logs
CREATE INDEX idx_audit_logs_user_time ON public.audit_logs (user_id, created_at DESC);
CREATE INDEX idx_audit_logs_resource ON public.audit_logs (resource_type, resource_id);

-- =============================================================================
-- 14. ROW LEVEL SECURITY (RLS) POLICIES — STRICT USER DATA ISOLATION
-- =============================================================================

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
ALTER TABLE public.capabilities              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.capability_versions       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_conversations       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_messages            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_pending_approvals   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs                ENABLE ROW LEVEL SECURITY;

-- Reference catalogs: authenticated users can read; writes restricted to backend/service role
CREATE POLICY colleges_read_auth ON public.colleges FOR SELECT TO authenticated USING (is_active = TRUE);
CREATE POLICY college_aliases_read_auth ON public.college_aliases FOR SELECT TO authenticated USING (is_active = TRUE);
CREATE POLICY capabilities_read_auth ON public.capabilities FOR SELECT TO authenticated USING (status = 'active');
CREATE POLICY capability_versions_read_auth ON public.capability_versions FOR SELECT TO authenticated USING (TRUE);

-- Profiles & Settings
CREATE POLICY profiles_own_select ON public.profiles FOR SELECT TO authenticated USING (id = auth.uid());
CREATE POLICY profiles_own_update ON public.profiles FOR UPDATE TO authenticated USING (id = auth.uid()) WITH CHECK (id = auth.uid());

CREATE POLICY settings_own_all ON public.user_networking_settings
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- User-owned domain tables (strictly scoped by user_id = auth.uid())
CREATE POLICY docs_own_all ON public.uploaded_documents
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY jobs_own_all ON public.processing_jobs
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY students_own_all ON public.students
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY li_profiles_own_all ON public.linkedin_profiles
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY matches_own_all ON public.student_profile_matches
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY mutual_checks_own_all ON public.mutual_connection_checks
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY conn_req_own_all ON public.connection_requests
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY conn_hist_own_select ON public.connection_status_history
    FOR SELECT TO authenticated USING (user_id = auth.uid());

CREATE POLICY reports_own_all ON public.excel_reports
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY agent_conv_own_all ON public.agent_conversations
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY agent_msg_own_all ON public.agent_messages
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

CREATE POLICY agent_approvals_own_all ON public.agent_pending_approvals
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- Audit logs: users can read ONLY their own logs; inserts happen via backend
CREATE POLICY audit_own_select ON public.audit_logs
    FOR SELECT TO authenticated USING (user_id = auth.uid());

-- =============================================================================
-- 15. SUPABASE STORAGE BUCKET POLICIES (Run after creating private buckets)
-- =============================================================================
-- Buckets: 'rvce-documents' (private), 'rvce-reports' (private)
-- Object path convention: {user_id}/{document_id}/{filename}

CREATE POLICY storage_docs_user_isolation ON storage.objects
    FOR ALL TO authenticated
    USING (
        bucket_id IN ('rvce-documents', 'rvce-reports')
        AND (storage.foldername(name))[1] = auth.uid()::TEXT
    )
    WITH CHECK (
        bucket_id IN ('rvce-documents', 'rvce-reports')
        AND (storage.foldername(name))[1] = auth.uid()::TEXT
    );
```

> **Note on FastAPI DB Connection Role:** When FastAPI connects using the Postgres `postgres`/service role, RLS is bypassed by Postgres superuser/bypassrls semantics—so FastAPI **must always** include `WHERE user_id = :authenticated_user_id` in every repository query. For defense-in-depth, FastAPI can also execute `SET LOCAL request.jwt.claim.sub = '...'` or use a non-bypass app role with RLS enabled. We apply **both** explicit SQL scoping and Postgres RLS.

---

## 9. Indexing, Constraints, Idempotency & Duplicate-Name Handling

### How Duplicate Names Are Handled

Suppose an uploaded placement sheet has:
- Row 4: `Rahul Kumar` | `RV College of Engineering` | `CSE` | `2025` | `Google`
- Row 11: `Rahul Kumar` | `RV College of Engineering` | `ECE` | `2025` | `Microsoft`
- Candidate pool also returns a third `Rahul Kumar` from `PES University`.

1. **No overwrite:** `uq_students_doc_row (document_id, source_row_number)` stores Row 4 and Row 11 as distinct `students` rows with separate UUIDs.
2. **Flagging, not dropping:** Both rows get `possible_duplicate_group_key = 'rahul kumar|rv college of engineering'` and `is_duplicate_flagged = TRUE` so the review UI alerts the user.
3. **Separate candidate fan-out:** `student_profile_matches` allows multiple candidate `linkedin_profiles` per student.
4. **College-first rejection:** The `PES University` candidate gets `college_match_status = 'COLLEGE_MISMATCH'` and `matching_decision = 'COLLEGE_MISMATCH'` — physically blocked from `ELIGIBLE` and from `REQUEST_PENDING`/`REQUEST_SENT` by both `CHECK` and trigger.
5. **Secondary disambiguation:** Between the two RVCE `Rahul Kumar` profiles, `secondary_signals` compares `branch`, `graduation_year`, and `company_name` as transparent evidence for user review.

### Idempotency Guarantees

| Operation | Mechanism | Prevents |
|---|---|---|
| Re-uploading same file | `sha256_checksum` lookup per `user_id` | Accidental duplicate batch creation (prompts user to reuse or confirm re-import) |
| Retrying batch job | `uq_processing_jobs_user_idem` | Duplicate concurrent jobs |
| Re-running matching | `uq_match_student_profile` & `uq_match_student_not_found` | Duplicate match rows per student-candidate pair |
| Re-running connection workflow | `uq_connection_requests_user_idem`, `uq_conn_user_student_match` | Duplicate workflow rows |
| Same person in two Excel uploads | `uq_conn_user_profile_active` on `(user_id, linkedin_profile_id)` | Sending a second request to someone who is `ALREADY_CONNECTED`, `REQUEST_PENDING`, or `REQUEST_SENT` |

---

## 10. Example SQL INSERT Statements

```sql
-- 1. Seed canonical RVCE college + aliases (plus another college for mismatch tests)
INSERT INTO public.colleges (id, canonical_name, normalized_name, short_code, city, state)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'RV College of Engineering', 'rv college of engineering', 'RVCE', 'Bengaluru', 'Karnataka'),
    ('22222222-2222-2222-2222-222222222222', 'PES University', 'pes university', 'PESU', 'Bengaluru', 'Karnataka');

INSERT INTO public.college_aliases (college_id, alias_name, normalized_alias, source)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'RVCE', 'rvce', 'official_abbreviation'),
    ('11111111-1111-1111-1111-111111111111', 'R.V. College of Engineering', 'r.v. college of engineering', 'admin_curated'),
    ('11111111-1111-1111-1111-111111111111', 'RVCE Bengaluru', 'rvce bengaluru', 'admin_curated'),
    ('11111111-1111-1111-1111-111111111111', 'Rashtreeya Vidyalaya College of Engineering', 'rashtreeya vidyalaya college of engineering', 'official_abbreviation');

-- 2. Uploaded placement document (assuming user UUID already exists from auth.users trigger)
INSERT INTO public.uploaded_documents (
    id, user_id, storage_path, original_filename, file_extension,
    mime_type, file_size_bytes, sha256_checksum, original_headers,
    processing_status, total_rows_detected, valid_rows_count
) VALUES (
    'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    '99999999-9999-9999-9999-999999999999',
    '99999999-9999-9999-9999-999999999999/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/rvce_placements_2025.xlsx',
    'rvce_placements_2025.xlsx',
    'xlsx',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    42180,
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    '["Student Name", "College", "Branch", "Grad Year", "Company"]'::JSONB,
    'APPROVED',
    3,
    3
);

-- 3. Processing job with snapshot of user-configured rule
INSERT INTO public.processing_jobs (
    id, user_id, document_id, job_type, status, idempotency_key,
    total_items, processed_items, succeeded_items, skipped_items,
    config_snapshot, started_at, completed_at
) VALUES (
    'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
    '99999999-9999-9999-9999-999999999999',
    'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    'STUDENT_MATCHING',
    'COMPLETED',
    'match-doc-aaaaaaaa-run-1',
    3, 3, 2, 1,
    '{"mutual_rule_type": "AT_LEAST_ONE", "college_matching": "mandatory"}'::JSONB,
    NOW() - INTERVAL '2 minutes',
    NOW()
);

-- 4. Extracted students — including TWO students both named "Rahul Kumar"!
INSERT INTO public.students (
    id, user_id, document_id, source_row_number,
    original_name, normalized_name,
    original_college_name, normalized_college_name, resolved_college_id,
    branch, graduation_year, company_name, raw_row_data,
    extraction_method, validation_status,
    possible_duplicate_group_key, is_duplicate_flagged, user_approved, approved_at
) VALUES
    (
        'c1111111-0000-0000-0000-000000000001',
        '99999999-9999-9999-9999-999999999999',
        'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 1,
        'Rahul Kumar', 'rahul kumar',
        'RVCE', 'rvce', '11111111-1111-1111-1111-111111111111',
        'CSE', 2025, 'Google',
        '{"Student Name":"Rahul Kumar","College":"RVCE","Branch":"CSE","Grad Year":2025,"Company":"Google"}'::JSONB,
        'openpyxl', 'APPROVED',
        'rahul kumar|rv college of engineering', TRUE, TRUE, NOW()
    ),
    (
        'c1111111-0000-0000-0000-000000000002',
        '99999999-9999-9999-9999-999999999999',
        'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 2,
        'Rahul Kumar', 'rahul kumar',
        'RV College of Engineering', 'rv college of engineering', '11111111-1111-1111-1111-111111111111',
        'ECE', 2025, 'Microsoft',
        '{"Student Name":"Rahul Kumar","College":"RV College of Engineering","Branch":"ECE","Grad Year":2025,"Company":"Microsoft"}'::JSONB,
        'openpyxl', 'APPROVED',
        'rahul kumar|rv college of engineering', TRUE, TRUE, NOW()
    ),
    (
        'c1111111-0000-0000-0000-000000000003',
        '99999999-9999-9999-9999-999999999999',
        'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 3,
        'Ananya Rao', 'ananya rao',
        'R.V. College of Engineering', 'r.v. college of engineering', '11111111-1111-1111-1111-111111111111',
        'ISE', 2024, 'Atlassian',
        '{"Student Name":"Ananya Rao","College":"R.V. College of Engineering","Branch":"ISE","Grad Year":2024,"Company":"Atlassian"}'::JSONB,
        'openpyxl', 'APPROVED',
        NULL, FALSE, TRUE, NOW()
    );

-- 5. Candidate LinkedIn profiles (user-provided / authorized source)
INSERT INTO public.linkedin_profiles (
    id, user_id, provider_type, profile_url, canonical_profile_url,
    full_name, normalized_name, current_company,
    original_college_name, normalized_college_name, resolved_college_id,
    branch, graduation_year, raw_evidence
) VALUES
    (
        'd1111111-0000-0000-0000-000000000001',
        '99999999-9999-9999-9999-999999999999', 'user_provided',
        'https://www.linkedin.com/in/rahul-kumar-rvce-cse/',
        'https://linkedin.com/in/rahul-kumar-rvce-cse',
        'Rahul Kumar', 'rahul kumar', 'Google',
        'RV College of Engineering', 'rv college of engineering', '11111111-1111-1111-1111-111111111111',
        'CSE', 2025, '{"source":"user_submitted_form"}'::JSONB
    ),
    (
        'd1111111-0000-0000-0000-000000000002',
        '99999999-9999-9999-9999-999999999999', 'user_provided',
        'https://www.linkedin.com/in/rahul-kumar-pesu/',
        'https://linkedin.com/in/rahul-kumar-pesu',
        'Rahul Kumar', 'rahul kumar', 'Microsoft',
        'PES University', 'pes university', '22222222-2222-2222-2222-222222222222',
        'ECE', 2025, '{"source":"user_submitted_form"}'::JSONB
    ),
    (
        'd1111111-0000-0000-0000-000000000003',
        '99999999-9999-9999-9999-999999999999', 'user_provided',
        'https://www.linkedin.com/in/ananya-rao-rvce/',
        'https://linkedin.com/in/ananya-rao-rvce',
        'Ananya Rao', 'ananya rao', 'Atlassian',
        'RVCE Bengaluru', 'rvce bengaluru', '11111111-1111-1111-1111-111111111111',
        'ISE', 2024, '{"source":"user_submitted_form"}'::JSONB
    );

-- 6. Student-Profile Matches
INSERT INTO public.student_profile_matches (
    id, user_id, student_id, linkedin_profile_id, processing_job_id, is_primary_candidate,
    college_match_status, college_match_method, college_match_evidence,
    secondary_signals, matching_decision, decision_reason, user_review_status
) VALUES
    -- Row 1: College MATCHED (alias RVCE -> RV College of Engineering) -> ELIGIBLE
    (
        'e1111111-0000-0000-0000-000000000001',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000001',
        'd1111111-0000-0000-0000-000000000001',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', TRUE,
        'MATCHED', 'ALIAS_EXACT',
        '{"student_original":"RVCE","candidate_original":"RV College of Engineering","canonical":"RV College of Engineering"}'::JSONB,
        '{"name_match":true,"branch_match":true,"grad_year_match":true,"company_match":true}'::JSONB,
        'ELIGIBLE', 'College matched via approved alias and mutual check passed.', 'APPROVED'
    ),
    -- Row 2: Same name, DIFFERENT college -> COLLEGE_MISMATCH (rejected!)
    (
        'e1111111-0000-0000-0000-000000000002',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000002',
        'd1111111-0000-0000-0000-000000000002',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', TRUE,
        'COLLEGE_MISMATCH', 'NONE',
        '{"student_canonical":"RV College of Engineering","candidate_canonical":"PES University"}'::JSONB,
        '{"name_match":true,"branch_match":true,"grad_year_match":true,"company_match":true}'::JSONB,
        'COLLEGE_MISMATCH', 'Rejected despite identical name/company/branch: college mismatch.', 'PENDING_REVIEW'
    ),
    -- Row 3: College MATCHED (alias RVCE Bengaluru -> RV College of Engineering) -> ELIGIBLE
    (
        'e1111111-0000-0000-0000-000000000003',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000003',
        'd1111111-0000-0000-0000-000000000003',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', TRUE,
        'MATCHED', 'ALIAS_EXACT',
        '{"student_original":"R.V. College of Engineering","candidate_original":"RVCE Bengaluru","canonical":"RV College of Engineering"}'::JSONB,
        '{"name_match":true,"branch_match":true,"grad_year_match":true,"company_match":true}'::JSONB,
        'ELIGIBLE', 'College matched via approved aliases.', 'APPROVED'
    );

-- 7. Mutual connection checks (only for college-matched candidates)
INSERT INTO public.mutual_connection_checks (
    user_id, match_id, linkedin_profile_id, check_status,
    mutual_count, configured_rule_type, configured_threshold, data_source, evidence
) VALUES
    (
        '99999999-9999-9999-9999-999999999999',
        'e1111111-0000-0000-0000-000000000001',
        'd1111111-0000-0000-0000-000000000001',
        'PASSED', 4, 'AT_LEAST_ONE', 1, 'user_declared',
        '{"note":"User confirmed 4 mutual RVCE seniors"}'::JSONB
    );

-- 8. Connection requests covering REQUEST_SENT, COLLEGE_MISMATCH, ALREADY_CONNECTED
INSERT INTO public.connection_requests (
    id, user_id, student_id, match_id, linkedin_profile_id, processing_job_id,
    idempotency_key, existing_connection_status, connection_status,
    action_mode, confirmed_by_user, confirmed_at, sent_at, skip_or_failure_reason, evidence
) VALUES
    (
        'f1111111-0000-0000-0000-000000000001',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000001',
        'e1111111-0000-0000-0000-000000000001',
        'd1111111-0000-0000-0000-000000000001',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        'doc-aaa-row-1-match-e1', 'NOT_CONNECTED', 'REQUEST_SENT',
        'human_in_the_loop', TRUE, NOW(), NOW(), NULL,
        '{"confirmed_action":"User clicked Mark as Sent after sending manually on LinkedIn"}'::JSONB
    ),
    (
        'f1111111-0000-0000-0000-000000000002',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000002',
        'e1111111-0000-0000-0000-000000000002',
        'd1111111-0000-0000-0000-000000000002',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        'doc-aaa-row-2-match-e2', 'NOT_CHECKED', 'COLLEGE_MISMATCH',
        'none', FALSE, NULL, NULL,
        'Candidate college (PES University) does not match placement college (RV College of Engineering).',
        '{}'::JSONB
    ),
    (
        'f1111111-0000-0000-0000-000000000003',
        '99999999-9999-9999-9999-999999999999',
        'c1111111-0000-0000-0000-000000000003',
        'e1111111-0000-0000-0000-000000000003',
        'd1111111-0000-0000-0000-000000000003',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        'doc-aaa-row-3-match-e3', 'CONNECTED', 'ALREADY_CONNECTED',
        'none', TRUE, NOW(), NULL,
        'User confirmed already connected; no duplicate request initiated.',
        '{"source":"user_confirmed_existing_connection"}'::JSONB
    );
```

---

## 11. Example SQL Queries (All 8 Required Queries)

```sql
-- ---------------------------------------------------------------------------
-- Q1. Fetch all students extracted from an uploaded document (paginated)
-- ---------------------------------------------------------------------------
SELECT
    s.id,
    s.source_row_number,
    s.original_name,
    s.normalized_name,
    s.original_college_name,
    c.canonical_name AS resolved_college,
    s.branch,
    s.graduation_year,
    s.company_name,
    s.validation_status,
    s.validation_errors,
    s.is_duplicate_flagged
FROM public.students s
LEFT JOIN public.colleges c ON c.id = s.resolved_college_id
WHERE s.user_id = :user_id
  AND s.document_id = :document_id
ORDER BY s.source_row_number ASC
LIMIT :limit OFFSET :offset;

-- ---------------------------------------------------------------------------
-- Q2. Find possible duplicate student names within a user's document
-- ---------------------------------------------------------------------------
SELECT
    s.normalized_name,
    COUNT(*) AS occurrence_count,
    ARRAY_AGG(s.source_row_number ORDER BY s.source_row_number) AS row_numbers,
    ARRAY_AGG(
        jsonb_build_object(
            'student_id', s.id,
            'college', COALESCE(c.canonical_name, s.original_college_name),
            'branch', s.branch,
            'grad_year', s.graduation_year,
            'company', s.company_name
        ) ORDER BY s.source_row_number
    ) AS records
FROM public.students s
LEFT JOIN public.colleges c ON c.id = s.resolved_college_id
WHERE s.user_id = :user_id
  AND s.document_id = :document_id
GROUP BY s.normalized_name
HAVING COUNT(*) > 1
ORDER BY occurrence_count DESC, s.normalized_name ASC;

-- ---------------------------------------------------------------------------
-- Q3. Check college matching outcomes for a document (with alias evidence)
-- ---------------------------------------------------------------------------
SELECT
    s.source_row_number,
    s.original_name AS student_name,
    s.original_college_name AS placement_college_raw,
    sc.canonical_name AS placement_college_canonical,
    lp.full_name AS candidate_name,
    lp.original_college_name AS candidate_college_raw,
    lc.canonical_name AS candidate_college_canonical,
    m.college_match_status,
    m.college_match_method,
    m.college_match_evidence,
    m.matching_decision
FROM public.students s
LEFT JOIN public.colleges sc ON sc.id = s.resolved_college_id
LEFT JOIN public.student_profile_matches m ON m.student_id = s.id AND m.user_id = :user_id
LEFT JOIN public.linkedin_profiles lp ON lp.id = m.linkedin_profile_id
LEFT JOIN public.colleges lc ON lc.id = lp.resolved_college_id
WHERE s.user_id = :user_id
  AND s.document_id = :document_id
ORDER BY s.source_row_number ASC, m.evaluated_at DESC;

-- ---------------------------------------------------------------------------
-- Q4. Fetch ONLY candidates that passed mandatory college validation
-- ---------------------------------------------------------------------------
SELECT
    m.id AS match_id,
    s.original_name,
    s.company_name,
    lp.full_name AS candidate_name,
    lp.profile_url,
    m.college_match_method,
    m.college_match_evidence,
    m.secondary_signals,
    m.matching_decision,
    m.user_review_status
FROM public.student_profile_matches m
JOIN public.students s ON s.id = m.student_id
JOIN public.linkedin_profiles lp ON lp.id = m.linkedin_profile_id
WHERE m.user_id = :user_id
  AND s.document_id = :document_id
  AND m.college_match_status = 'MATCHED'
ORDER BY s.source_row_number ASC;

-- ---------------------------------------------------------------------------
-- Q5. Check latest mutual-connection verification outcome per match
-- ---------------------------------------------------------------------------
SELECT DISTINCT ON (mc.match_id)
    mc.match_id,
    s.original_name,
    lp.profile_url,
    mc.check_status,
    mc.mutual_count,
    mc.configured_rule_type,
    mc.configured_threshold,
    mc.data_source,
    mc.evidence,
    mc.checked_at
FROM public.mutual_connection_checks mc
JOIN public.student_profile_matches m ON m.id = mc.match_id
JOIN public.students s ON s.id = m.student_id
JOIN public.linkedin_profiles lp ON lp.id = mc.linkedin_profile_id
WHERE mc.user_id = :user_id
  AND s.document_id = :document_id
ORDER BY mc.match_id, mc.checked_at DESC;

-- ---------------------------------------------------------------------------
-- Q6. Find students who are ALREADY_CONNECTED (prevent duplicate outreach)
-- ---------------------------------------------------------------------------
SELECT
    s.source_row_number,
    s.original_name,
    s.company_name,
    lp.profile_url,
    cr.existing_connection_status,
    cr.connection_status,
    cr.confirmed_at,
    cr.evidence
FROM public.connection_requests cr
JOIN public.students s ON s.id = cr.student_id
LEFT JOIN public.linkedin_profiles lp ON lp.id = cr.linkedin_profile_id
WHERE cr.user_id = :user_id
  AND cr.connection_status = 'ALREADY_CONNECTED'
ORDER BY cr.updated_at DESC;

-- ---------------------------------------------------------------------------
-- Q7. Fetch skipped / rejected / failed / manual-review candidates & reasons
-- ---------------------------------------------------------------------------
SELECT
    s.source_row_number,
    s.original_name,
    s.original_college_name,
    lp.full_name AS candidate_name,
    lp.original_college_name AS candidate_college,
    cr.connection_status,
    COALESCE(cr.skip_or_failure_reason, m.decision_reason) AS reason,
    cr.updated_at
FROM public.connection_requests cr
JOIN public.students s ON s.id = cr.student_id
LEFT JOIN public.student_profile_matches m ON m.id = cr.match_id
LEFT JOIN public.linkedin_profiles lp ON lp.id = cr.linkedin_profile_id
WHERE cr.user_id = :user_id
  AND s.document_id = :document_id
  AND cr.connection_status IN (
      'COLLEGE_MISMATCH',
      'COLLEGE_UNVERIFIED',
      'MUTUAL_CONNECTION_FAILED',
      'MUTUAL_CONNECTION_UNVERIFIED',
      'SKIPPED',
      'REQUEST_FAILED',
      'USER_NOT_FOUND',
      'STATUS_UNVERIFIED',
      'MANUAL_REVIEW_REQUIRED'
  )
ORDER BY s.source_row_number ASC;

-- ---------------------------------------------------------------------------
-- Q8. Generate complete auditable Excel reporting dataset for a document
-- ---------------------------------------------------------------------------
WITH latest_mutual AS (
    SELECT DISTINCT ON (match_id) *
    FROM public.mutual_connection_checks
    WHERE user_id = :user_id
    ORDER BY match_id, checked_at DESC
)
SELECT
    s.source_row_number,
    s.raw_row_data,
    s.original_name AS original_student_name,
    s.normalized_name AS normalized_student_name,
    COALESCE(sc.canonical_name, s.original_college_name) AS placement_college_name,
    lp.full_name AS candidate_profile_name,
    lp.profile_url AS candidate_profile_url,
    COALESCE(lc.canonical_name, lp.original_college_name) AS candidate_college_name,
    COALESCE(m.college_match_status, 'NOT_EVALUATED') AS college_matching_result,
    m.college_match_method,
    COALESCE(lm.check_status, 'NOT_CHECKED') AS mutual_connection_result,
    lm.mutual_count,
    jsonb_build_object(
        'college_evidence', COALESCE(m.college_match_evidence, '{}'::JSONB),
        'secondary_signals', COALESCE(m.secondary_signals, '{}'::JSONB),
        'mutual_evidence', COALESCE(lm.evidence, '{}'::JSONB)
    ) AS matching_evidence,
    COALESCE(m.matching_decision, 'USER_NOT_FOUND') AS final_matching_decision,
    COALESCE(cr.connection_status, 'MANUAL_REVIEW_REQUIRED') AS connection_status,
    COALESCE(cr.skip_or_failure_reason, m.decision_reason) AS skip_or_failure_reason,
    COALESCE(cr.updated_at, m.evaluated_at, s.updated_at) AS processing_timestamp
FROM public.students s
LEFT JOIN public.colleges sc ON sc.id = s.resolved_college_id
LEFT JOIN LATERAL (
    SELECT * FROM public.student_profile_matches spm
    WHERE spm.student_id = s.id AND spm.user_id = :user_id
    ORDER BY spm.is_primary_candidate DESC, spm.evaluated_at DESC
    LIMIT 1
) m ON TRUE
LEFT JOIN public.linkedin_profiles lp ON lp.id = m.linkedin_profile_id
LEFT JOIN public.colleges lc ON lc.id = lp.resolved_college_id
LEFT JOIN latest_mutual lm ON lm.match_id = m.id
LEFT JOIN LATERAL (
    SELECT * FROM public.connection_requests crr
    WHERE crr.student_id = s.id AND crr.user_id = :user_id
      AND (crr.match_id = m.id OR crr.match_id IS NULL)
    ORDER BY crr.updated_at DESC
    LIMIT 1
) cr ON TRUE
WHERE s.user_id = :user_id
  AND s.document_id = :document_id
ORDER BY s.source_row_number ASC;
```

---

## 12. Alembic Migration Strategy & Supabase Auth Mapping

### Alembic Strategy

1. **Direct connection for DDL:** Alembic runs against Supabase's **Direct / Session Pooler connection** (`DATABASE_MIGRATION_URL`, port `5432`), never transaction-pooled port `6543`, because DDL & advisory locks require session state.
2. **Exclude Supabase & LangGraph internal schemas/tables:** In `alembic/env.py`, implement `include_object()` to skip:
   - Any schema other than `public` (ignores `auth`, `storage`, `extensions`, `realtime`).
   - LangGraph checkpointer tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`), which are managed exclusively by `AsyncPostgresSaver.setup()`.
3. **Explicit SQL migrations for DB invariants:** Triggers (`handle_new_user`, `set_updated_at`, `enforce_college_first_on_connection`), extensions (`pg_trgm`), partial unique indexes, and RLS policies are written explicitly via `op.execute(...)` inside versioned Alembic revisions and reviewed before applying.
4. **Baseline revision ordering:**
   - `0001_phase1_core_schema.py` (colleges, aliases, profiles, settings, documents, jobs, students, linkedin_profiles, matches, mutual checks, connection requests, status history, excel reports, audit logs, triggers, indexes, RLS).
   - `0002_seed_rvce_college_aliases.py` (idempotent `ON CONFLICT DO NOTHING` seed for RVCE + approved aliases).
   - `0003_phase2_capabilities_and_agent.py` (`capabilities`, `capability_versions`, `agent_conversations`, `agent_messages`, `agent_pending_approvals`, indexes, RLS).

### Supabase Auth -> Application `profiles` Mapping

1. User registers via Supabase Auth (`supabase.auth.signUp({ email, password, options: { data: { full_name } } })`).
2. Supabase inserts a row into `auth.users` with a stable UUID `id`.
3. Trigger `on_auth_user_created` executes `public.handle_new_user()` (`SECURITY DEFINER`, `SET search_path = ''`) to atomically create `public.profiles(id = auth.users.id)` and `public.user_networking_settings(user_id = auth.users.id)`.
4. On every authenticated API request, FastAPI verifies the Supabase JWT and reads `payload["sub"]` as the **only** source of `current_user.id`.
5. If a profile row is somehow missing (e.g., pre-migration test user), FastAPI rejects with `403 PROFILE_NOT_INITIALIZED` rather than trusting a body-supplied `user_id`.

---

## 13. Student Matching Decision Flow (College-First)

![College-First Student Matching Decision Flow](docs/diagrams/05-college-first-matching-flow.svg)

> *Open the standalone vector diagram: [`docs/diagrams/05-college-first-matching-flow.svg`](docs/diagrams/05-college-first-matching-flow.svg)*

```text
Start: Approved Student Record
  │
  ▼
Step 1: Search Candidate Profiles (authorized API or user-provided)
  │
  ├── None found ───────────────────────────► USER_NOT_FOUND (stop)
  │
  ▼ (for each candidate)
Step 2: Normalize College Names + Lookup colleges & college_aliases
  │
  ▼
< PRIORITY 1: COLLEGE VERIFICATION (MANDATORY) >
  ├── Missing / Unknown ────────────────────► COLLEGE_UNVERIFIED ──► MANUAL_REVIEW_REQUIRED
  ├── Canonical IDs differ ─────────────────► COLLEGE_MISMATCH ────► REJECT & SKIP (DB blocked!)
  │                                           (even if name/branch/company match!)
  ▼ MATCHED
< SCENARIO 1: EXISTING CONNECTION CHECK >
  ├── Cannot verify ────────────────────────► STATUS_UNVERIFIED ───► MANUAL_REVIEW_REQUIRED
  ├── Already connected ────────────────────► ALREADY_CONNECTED ───► Stop (no new request)
  │
  ▼ Not connected
< PRIORITY 2: MUTUAL-CONNECTION CHECK >
  ├── Data unavailable ─────────────────────► MUTUAL_CONNECTION_UNVERIFIED ──► MANUAL_REVIEW_REQUIRED
  ├── Rule NOT satisfied ───────────────────► MUTUAL_CONNECTION_FAILED ──────► SKIPPED
  │
  ▼ PASSED
Priority 3: Secondary Signals (name, branch, grad_year, company -> JSONB evidence)
  │
  ▼
matching_decision = ELIGIBLE  (await user review & approval)
  ├── User rejects / skips ─────────────────► SKIPPED (save reason)
  └── User approves ──► REQUEST_PENDING ──┬─► Verified (ref OR user confirmed) ─► REQUEST_SENT
                                          └─► Provider API error ───────────────► REQUEST_FAILED
```

### College-Name Normalization Algorithm

1. Unicode NFKC normalization -> lowercase -> trim.
2. Replace `&` with `and`, strip periods/commas/hyphens/extra whitespace (e.g., `"R.V."` -> `"rv"`).
3. Remove non-distinctive punctuation; preserve exact `original_college_name` alongside `normalized_college_name`.
4. Exact lookup against `colleges.normalized_name` -> `EXACT_NORMALIZED`.
5. Exact lookup against `college_aliases.normalized_alias` (active rows only) -> `ALIAS_EXACT`.
6. **Never auto-confirm fuzzy trigram matches!** Trigram similarity (`similarity() >= 0.65`) is only used to *suggest* a possible college to the user for `MANUAL_CONFIRMED` approval; until confirmed, it stays `COLLEGE_UNVERIFIED`.

---

## 14. Connection Request Workflow & All 12 Statuses

### Scenario Mapping

- **Scenario 1 (Already Connected):** Before preparing a new request, check existing status via the configured provider. If `CONNECTED` -> `ALREADY_CONNECTED` (never initiates another request; batch continues). If unverifiable -> `STATUS_UNVERIFIED` -> manual review.
- **Scenario 2 (Duplicate Names & Validation Failure):** Evaluate every candidate independently. College mismatch -> `COLLEGE_MISMATCH` (skip only this candidate). Unverified college -> `COLLEGE_UNVERIFIED`. Failed mutual rule -> `MUTUAL_CONNECTION_FAILED`. Batch **never aborts** on one failure.
- **Scenario 3 (Auditable Excel Reporting):** Every single student row gets a status from the canonical 12-status set below, preserving all original columns and recording exact reasons & timestamps.

### Complete 12-Status Matrix

| Status | Trigger Condition | Blocks New Request? | Next Action |
|---|---|---|---|
| `REQUEST_SENT` | Verified via authorized API `provider_reference_id` OR explicit user confirmation (`confirmed_by_user = TRUE`) | Yes (terminal, unique index) | Track reply / complete |
| `ALREADY_CONNECTED` | Existing connection confirmed `CONNECTED` | Yes (terminal, unique index) | None — continue batch |
| `USER_NOT_FOUND` | Zero reliable candidate profiles found | Yes | Optional manual URL entry |
| `COLLEGE_MISMATCH` | Candidate college != placement college | Yes (DB trigger enforced) | Rejected & skipped |
| `COLLEGE_UNVERIFIED` | College missing or alias unresolved | Yes (DB trigger enforced) | Manual review / alias approval |
| `MUTUAL_CONNECTION_FAILED` | Configured mutual rule not met | Yes | Skipped |
| `MUTUAL_CONNECTION_UNVERIFIED` | Mutual-connection data unavailable | Yes | Manual review |
| `SKIPPED` | Validation failure or user manually skipped | Yes | Retain reason in report |
| `REQUEST_PENDING` | Eligible + approved, awaiting API response or user confirmation | Yes (deduped) | Confirm sent / mark failed |
| `REQUEST_FAILED` | Authorized integration attempt failed | Retryable via new attempt | Inspect error & retry |
| `STATUS_UNVERIFIED` | Existing connection status could not be checked | Yes | Manual review |
| `MANUAL_REVIEW_REQUIRED` | Ambiguous match / duplicate name / unverified signal | Yes | User approves or skips |

---

## 15. Excel Status-Report Design

Generated using `openpyxl` and stored privately in Supabase Storage (`rvce-reports/{user_id}/{document_id}/report_v{n}.xlsx`).

### Workbook Structure

1. **Sheet 1: `Summary`** — Document filename, upload date, processing job ID, rule snapshot (`mutual_rule_type`, threshold), timestamp, and exact counts per all 12 statuses + color-coded visual summary table.
2. **Sheet 2: `Connection Report`** — Frozen header row, auto-filter enabled, conditional fill colors by status, containing:
   - **All original uploaded columns preserved verbatim first** (from `uploaded_documents.original_headers` + `students.raw_row_data`) — zero original data deleted or overwritten!
   - **Separator + Appended Audit Columns (`RVCE_AI_*`):**
     1. `RVCE_AI_Source_Row`
     2. `RVCE_AI_Original_Student_Name`
     3. `RVCE_AI_Normalized_Student_Name`
     4. `RVCE_AI_Placement_College`
     5. `RVCE_AI_Candidate_Profile_Name`
     6. `RVCE_AI_Candidate_Profile_URL` (clickable Excel hyperlink when present)
     7. `RVCE_AI_Candidate_College`
     8. `RVCE_AI_College_Match_Result` (`MATCHED` / `COLLEGE_MISMATCH` / `COLLEGE_UNVERIFIED`)
     9. `RVCE_AI_College_Match_Method`
     10. `RVCE_AI_Mutual_Connection_Result`
     11. `RVCE_AI_Mutual_Count`
     12. `RVCE_AI_Matching_Evidence` (compact readable JSON summary)
     13. `RVCE_AI_Final_Matching_Decision`
     14. `RVCE_AI_Connection_Status` (one of the 12 exact statuses)
     15. `RVCE_AI_Skip_Or_Failure_Reason`
     16. `RVCE_AI_Processing_Timestamp` (ISO-8601 UTC)
3. **Sheet 3: `Skipped & Review Queue`** — Filtered view of records requiring attention or rejected with exact reasons.
4. **Sheet 4: `Audit Metadata`** — Job ID, report version, alias version count, and note confirming non-automated/verified status integrity.

> **Security:** Every cell string starting with `=`, `+`, `-`, `@`, `\t`, or `\r` is sanitized (prefixed or written as explicit string type) to prevent **CSV/Excel formula injection**!

---

## 16. Authentication, JWT & Authorization Architecture

![Authentication, JWT & Authorization Sequence](docs/diagrams/06-auth-jwt-sequence.svg)

> *Open the standalone vector diagram: [`docs/diagrams/06-auth-jwt-sequence.svg`](docs/diagrams/06-auth-jwt-sequence.svg)*

```text
React SPA                Supabase Auth             FastAPI Backend             PostgreSQL (RLS)
   │                          │                           │                           │
   ├─1. signUp/signIn/reset──►│                           │                           │
   │◄─2. Email verify link────┤                           │                           │
   │◄─3. Access JWT (sub)─────┤                           │                           │
   │                          │                           │                           │
   ├─4. GET /api/v1/documents (Bearer <JWT>)─────────────►│                           │
   │                          │        5. Verify signature, iss, aud, exp             │
   │                          │           Extract user_id = claims["sub"]             │
   │                          │                           ├─6. WHERE user_id = :sub──►│
   │                          │                           │◄─7. User-scoped rows──────┤
   │◄─8. 200 OK (paginated DTO; 401 if invalid/expired)───┤                           │
```

- **Key security controls:**
  - Validate signature, `iss`, `aud`, and `exp` on every protected route. Reject expired/malformed/wrong-audience tokens with `401`.
  - Support both **asymmetric JWKS verification** (recommended Supabase default, keys cached in memory with TTL and auto-refresh on unknown `kid`) and HS256 secret fallback.
  - Never expose `SUPABASE_SERVICE_ROLE_KEY` or `GEMINI_API_KEY` to Vite (`VITE_*` variables contain ONLY `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, and `VITE_API_BASE_URL`).
  - Frontend `<ProtectedRoute>` redirects unauthenticated or unverified-email users to `/login` / `/verify-email`.

---

## 17. LangGraph State, Nodes & Tool-Calling Architecture

### `AgentState` Schema (TypedDict / Pydantic)

```python
class AgentState(TypedDict):
    user_id: str                                # Verified JWT sub (immutable)
    thread_id: str                              # Maps 1:1 to agent_conversations.id
    user_role: str                              # 'student' | 'admin'
    user_permissions: list[str]                 # Derived from role on every turn
    conversation_history: Annotated[list[BaseMessage], add_messages]
    current_page: str                           # e.g. '/settings'
    current_module: str                         # e.g. 'settings'
    current_tab: str | None                     # Optional active tab context
    user_intent: str | None
    discovered_capabilities: list[dict]         # Top-K metadata hits
    selected_capability: dict | None            # Full registry row + schema
    tool_arguments: dict                        # Validated against input_schema
    tool_results: list[dict]                    # Structured handler outputs
    pending_action: dict | None                 # Sensitive action awaiting approval
    approval_status: Literal["none", "pending", "approved", "rejected"]
    frontend_actions: list[dict]                # Ordered UIAction instructions
    audit_events: list[dict]
    final_response: str
    error: str | None
```

### The 3 Generic Dynamic Tools

Instead of hardcoding 30+ LLM tools for every button/modal:

| Tool Name | Input Schema | Behavior | Safety Rules |
|---|---|---|---|
| `discover_capabilities` | `{ query: str, module?: str, current_page?: str, limit?: int (<=10) }` | Queries `capabilities` (`status = 'active'`) using `pg_trgm` similarity + `keywords` array + route boost. | Filters out capabilities the user lacks permission for (and re-checks again at execution!). |
| `get_capability_details` | `{ capability_id: str }` | Returns full metadata: `page`, `route_path`, `action_type`, `target`, `component_id`, `input_schema`, `requires_confirmation`, `version`. | Returns error if missing/disabled/deprecated. |
| `execute_capability` | `{ capability_id: str, expected_version: int, arguments: dict }` | Validates `expected_version`, validates `arguments` via `jsonschema`, **re-checks user permissions & policy**, triggers `interrupt()` if `requires_confirmation = TRUE`, calls approved Python handler (for API actions) or builds validated `UIAction` payload (for UI actions), logs to `audit_logs`. | **Never** executes raw SQL, Python, shell, JS, or HTML. |

### Checkpointer & Retention

- Uses `AsyncPostgresSaver` from `langgraph-checkpoint-postgres` v3.3+ with `psycopg` pool (`autocommit=True`, `row_factory=dict_row`) connected to Supabase **Session Pooler / Direct** URL.
- Set `LANGGRAPH_STRICT_MSGPACK=true` to prevent unsafe deserialization.
- Thread isolation: every graph invocation uses `configurable={"thread_id": f"{user_id}:{conversation_id}"}` AND verifies `agent_conversations.user_id == current_user.id` before loading/resuming.
- Retention: periodic maintenance endpoint/admin task prunes checkpoints for `deleted` conversations or inactive threads older than 30 days (crucial for Supabase's 500 MB free DB cap).

---

## 18. Dynamic Capability Registry & React Component Registry

### Frontend Component Registry & Zustand Store

Each approved UI target registers a stable `component_id` and `version`:

```ts
export type UIActionType =
  | "NAVIGATE"
  | "OPEN_MODAL"
  | "CLOSE_MODAL"
  | "OPEN_DRAWER"
  | "SELECT_TAB"
  | "OPEN_PANEL"
  | "DISPLAY_FORM";

export interface UIActionInstruction {
  action_id: string;
  capability_id: string;
  capability_version: number;
  action_type: UIActionType;
  route_path?: string;          // Target page route, e.g. "/settings"
  target: string;               // Logical target ID, e.g. "api-key-create-modal"
  component_id?: string;        // Registered React component ID
  payload?: Record<string, unknown>;
}
```

### Critical Scenario 1: Same Route, Different Modal (`/settings` -> "Open API key creation")

![Same-Route Modal Sequence Diagram](docs/diagrams/07-same-route-modal-sequence.svg)

> *Open the standalone vector diagram: [`docs/diagrams/07-same-route-modal-sequence.svg`](docs/diagrams/07-same-route-modal-sequence.svg)*

```text
User (on /settings)     LangGraph Agent         UIActionExecutor (Zustand)      ApiKeyCreateModal
   │                          │                            │                            │
   ├─1. "Open API key"───────►│                            │                            │
   │    (current="/settings") ├─2. discover_capabilities -> settings.api_key.open_modal │
   │                          ├─3. target == current_page  (NO NAVIGATE needed!)        │
   │                          ├─4. Emit OPEN_MODAL────────►│                            │
   │                          │                            ├─5. Validate ver & registry │
   │                          │                            ├─6. openModal(...)─────────►│
   │◄─7. Modal opens instantly (no reload/navigation)──────┴────────────────────────────┤
```

### Critical Scenario 2: Cross-Route Navigation + Modal (`/dashboard` -> "Open API key creation")

![Cross-Route Navigation + Modal Sequence Diagram](docs/diagrams/08-cross-route-modal-sequence.svg)

> *Open the standalone vector diagram: [`docs/diagrams/08-cross-route-modal-sequence.svg`](docs/diagrams/08-cross-route-modal-sequence.svg)*

```text
User (/dashboard)    LangGraph Agent    UIActionExecutor    React Router    SettingsPage    ApiKeyCreateModal
   │                        │                  │                 │               │                  │
   ├─1. "Open API key"─────►│                  │                 │               │                  │
   │                        ├─2. target != current_page -> [NAVIGATE /settings, OPEN_MODAL]         │
   │                        ├─3. Return list──►│                 │               │                  │
   │                        │                  ├─4. Enqueue modal under "/settings" in Zustand      │
   │                        │                  ├─5. navigate()──►│               │                  │
   │                        │                  │                 ├─6. Mount page►│                  │
   │                        │                  │◄─7. markRouteReady("/settings")─┤                  │
   │                        │                  ├─8. Flush queue -> openModal()─────────────────────►│
   │◄─9. Navigated & modal opened seamlessly!──┴─────────────────┴───────────────┴──────────────────┤
```

### Version Sync & Cache Invalidation

- On app boot (and periodically), `GET /api/v1/capabilities/manifest` returns `{ capability_id, version, action_type, target, status }[]` with an `ETag`.
- The UI executor checks `action.capability_version === registeredComponent.version` (or compatible major version). On mismatch, it invalidates the manifest cache, logs a structured warning, shows a graceful toast ("UI updated — please refresh"), and **never** executes an incompatible payload.
- **Honest architectural limitation:** Adding a brand-new business capability still requires a developer to write and register the approved React component/handler. The registry eliminates rewriting the *central LangGraph orchestration* for every new button or dialog.

---

## 19. Complete REST API Endpoint Specification

All application endpoints live under `/api/v1` and require `Authorization: Bearer <Supabase JWT>` except `/health` and `/health/ready`.

| Group | Method | Path | Purpose |
|---|---|---|---|
| **Health** | `GET` | `/health` | Render wake/liveness check (no DB hit) |
| | `GET` | `/health/ready` | DB connectivity readiness check |
| **Auth / Profile** | `GET` | `/api/v1/me` | Return authenticated user profile & role |
| | `PATCH` | `/api/v1/me` | Update own profile metadata |
| | `GET` / `PATCH` | `/api/v1/me/settings` | Read/update configurable mutual-connection rule |
| **Colleges** | `GET` | `/api/v1/colleges` | Search canonical colleges & aliases (paginated) |
| | `POST` | `/api/v1/colleges` | Create canonical college (admin only) |
| | `POST` | `/api/v1/colleges/{id}/aliases` | Add approved college alias (admin/curated) |
| **Documents** | `POST` | `/api/v1/documents/upload` | Upload PDF/`.xlsx`/`.xls`, store in Supabase, start extraction |
| | `GET` | `/api/v1/documents` | List user's uploaded documents (paginated) |
| | `GET` | `/api/v1/documents/{id}` | Document details, processing status & summary counts |
| | `GET` | `/api/v1/documents/{id}/students` | Extracted student rows incl. failed/incomplete/duplicates |
| | `POST` | `/api/v1/documents/{id}/students/approve` | Bulk approve/correct extracted rows |
| **Students** | `PATCH` | `/api/v1/students/{id}` | Edit/correct extracted fields & re-run college normalization |
| | `GET` | `/api/v1/students/{id}/duplicates` | Return possible duplicate-name siblings |
| **Matching** | `POST` | `/api/v1/documents/{id}/match` | Run idempotent college-first matching batch |
| | `POST` | `/api/v1/students/{id}/candidates` | Add authorized/user-provided LinkedIn candidate profile |
| | `GET` | `/api/v1/documents/{id}/matches` | Filter matches by `college_match_status` / `matching_decision` |
| | `POST` | `/api/v1/matches/{id}/mutual-check` | Record/run mutual-connection verification |
| | `POST` | `/api/v1/matches/{id}/review` | User approves/rejects/confirms manual college match |
| **Connections** | `GET` | `/api/v1/connections/eligible` | List eligible approved candidates awaiting workflow |
| | `POST` | `/api/v1/connections/prepare` | Check existing status & create `REQUEST_PENDING` / `ALREADY_CONNECTED` / `SKIPPED` |
| | `POST` | `/api/v1/connections/{id}/confirm` | Record user-confirmed `REQUEST_SENT` or `ALREADY_CONNECTED` or `SKIPPED` |
| | `GET` | `/api/v1/connections` | Paginated connection workflow table & filters |
| | `GET` | `/api/v1/connections/{id}/history` | Immutable status-transition timeline |
| **Jobs** | `GET` | `/api/v1/jobs/{id}` | Poll/inspect recoverable processing job progress |
| **Reports** | `POST` | `/api/v1/documents/{id}/reports/excel` | Generate versioned Excel status report & store in Supabase |
| | `GET` | `/api/v1/documents/{id}/reports` | List generated report versions |
| | `GET` | `/api/v1/reports/{id}/download` | Return short-lived signed Supabase Storage download URL |
| | `GET` | `/api/v1/documents/{id}/stats` | Batch-level counts across all 12 statuses |
| **Phase 2: Agent** | `GET` | `/api/v1/capabilities/manifest` | Active capability manifest + ETag for frontend sync |
| | `POST` | `/api/v1/capabilities` | Register/update capability (admin only) |
| | `POST` | `/api/v1/agent/conversations` | Create new conversation thread |
| | `GET` | `/api/v1/agent/conversations` | List user's conversations |
| | `GET` | `/api/v1/agent/conversations/{id}/messages` | Paginated thread messages |
| | `POST` | `/api/v1/agent/chat` | Send message to LangGraph agent -> response + `ui_actions` |
| | `POST` | `/api/v1/agent/approvals/{id}/decision` | Approve or reject paused sensitive action & resume graph |
| | `GET` | `/api/v1/audit-logs` | View user's own audit logs (admin sees all) |

---

## 20. Frontend Architecture & Folder Structure

```text
frontend/
├── index.html
├── package.json
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.ts
├── .env.example
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── app/
    │   ├── router.tsx                 # Protected routes + lazy pages
    │   ├── providers.tsx              # QueryClient, AuthProvider, Theme
    │   └── layout/AppShell.tsx        # Sidebar, Topbar, Agent Drawer toggle
    ├── lib/
    │   ├── supabase.ts                # Supabase client (ANON key only!)
    │   ├── apiClient.ts               # Axios instance + JWT interceptor + cold-start retry
    │   └── queryKeys.ts
    ├── types/
    │   ├── domain.ts                  # Student, Match, Connection, Report DTOs
    │   └── capabilities.ts            # UIActionInstruction & registry types
    ├── stores/
    │   ├── authStore.ts               # Session/profile state
    │   ├── uiRegistryStore.ts         # Zustand modal/drawer/tab/pending-action queue
    │   └── agentStore.ts              # Active thread, streaming/loading, approval modal
    ├── registry/
    │   ├── componentRegistry.ts       # Maps component_id -> React component + version
    │   ├── uiActionExecutor.ts        # Validates & runs same-route / cross-route actions
    │   └── useRegisterPageReady.ts    # Hook signaling page mount completion
    ├── features/
    │   ├── auth/                      # Login, Register, VerifyEmail, ResetPassword
    │   ├── dashboard/                 # Batch stats, cold-start banner, quick actions
    │   ├── documents/                 # Dropzone upload, extraction review & error list
    │   ├── matching/                  # College-first evidence drawer, duplicate badges
    │   ├── connections/               # Eligible queue, human-in-the-loop confirm modal
    │   ├── reports/                   # Report generator & version download history
    │   ├── settings/                  # Mutual-connection rules, notifications, API keys modal
    │   └── agent/                     # Chat panel, tool trace pill, approval confirmation card
    └── components/ui/                 # shadcn/ui components
```

---

## 21. Backend Architecture & Folder Structure

```text
backend/
├── requirements.txt                   # Created in Phase 0
├── alembic.ini
├── .env.example
├── alembic/
│   ├── env.py                         # Skips auth/storage/LangGraph tables
│   └── versions/
│       ├── 0001_phase1_core_schema.py
│       ├── 0002_seed_rvce_college_aliases.py
│       └── 0003_phase2_capabilities_and_agent.py
├── app/
│   ├── main.py                        # FastAPI factory, CORS, exception handlers, lifespan
│   ├── core/
│   │   ├── config.py                  # pydantic-settings typed env config
│   │   ├── security.py                # PyJWT + JWKS verification + permission helpers
│   │   ├── logging.py                 # structlog config + request_id context
│   │   ├── rate_limit.py              # slowapi limiter
│   │   └── exceptions.py              # Typed domain errors -> HTTP mapping
│   ├── db/
│   │   ├── session.py                 # SQLAlchemy 2.x engine & AsyncSession factory
│   │   ├── base.py
│   │   └── models/                    # Mapped ORM models matching DDL
│   ├── schemas/                       # Pydantic v2 request/response DTOs
│   ├── repositories/                  # User-scoped SQL query layer (zero business logic)
│   ├── providers/
│   │   ├── storage.py                 # Supabase Storage upload / signed download URLs
│   │   ├── gemini.py                  # Optional ambiguous PDF fallback + Phase 2 LLM
│   │   └── linkedin/
│   │       ├── base.py                # Abstract LinkedInProvider interface
│   │       ├── human_in_the_loop.py   # Default safe MVP provider
│   │       └── authorized_api.py      # Stub/adapter for official API access
│   ├── services/
│   │   ├── extraction_service.py      # PyMuPDF, pdfplumber, openpyxl, xlrd pipeline
│   │   ├── normalization_service.py   # Name/college normalization & alias resolution
│   │   ├── matching_service.py        # Priority-1 college -> Priority-2 mutual -> Priority-3
│   │   ├── connection_service.py      # Scenario 1/2/3 workflow + status history writes
│   │   ├── report_service.py          # openpyxl 4-sheet auditable workbook generator
│   │   └── audit_service.py
│   ├── agent/                         # Phase 2
│   │   ├── state.py                   # AgentState TypedDict
│   │   ├── checkpointer.py            # AsyncPostgresSaver + psycopg3 pool
│   │   ├── graph.py                   # 8-node StateGraph builder
│   │   ├── tools.py                   # discover/get_details/execute_capability
│   │   ├── policy.py                  # Re-check perms, schema, version, risk level
│   │   └── handlers/                  # Approved backend capability handlers
│   └── api/
│       ├── deps.py                    # get_current_user, get_db, require_admin
│       └── v1/
│           ├── router.py
│           ├── health.py
│           ├── profile.py
│           ├── colleges.py
│           ├── documents.py
│           ├── students.py
│           ├── matches.py
│           ├── connections.py
│           ├── jobs.py
│           ├── reports.py
│           ├── capabilities.py        # Phase 2
│           ├── agent.py               # Phase 2
│           └── audit.py
└── tests/
    ├── conftest.py                    # Fixtures, test DB, fake JWTs
    ├── unit/                          # Normalizer, college matching, Excel sanitizer
    ├── integration/                   # API isolation, upload -> report, idempotency
    └── agent/                         # Phase 2 stub LLM, routing, approvals, version mismatch
```

---

## 22. Security, Audit & LinkedIn Safety Design

1. **Authentication & Authorization:** Verified JWT on every endpoint; `user_id` derived solely from `claims["sub"]`. Permission checks run **twice** in Phase 2 (once during discovery filter, once inside `policy_and_permission_gate` at execution time).
2. **File Upload Hardening:** Extension allowlist (`.pdf`, `.xlsx`, `.xls`), file magic-byte verification, 10 MB size cap, sanitized UUID storage paths, SHA-256 checksum, private storage buckets, short-lived signed download URLs (e.g., 120s TTL).
3. **Excel Formula Injection Defense:** All untrusted text cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` are neutralized before writing `.xlsx` reports.
4. **Prompt Injection Mitigation (Phase 2):** Uploaded student names/notes and raw web evidence are passed to Gemini inside delimited data blocks, never concatenated into system prompts. Tool arguments are validated against strict JSON Schema (`additionalProperties: false`).
5. **Sensitive Actions:** Actions flagged `requires_confirmation = TRUE` (e.g., marking a connection sent, deleting a document, changing mutual rules, generating bulk reports if desired) pause the LangGraph graph via `interrupt()` and require explicit UI approval via `/agent/approvals/{id}/decision`.
6. **Zero Secret Leakage:** Gemini API key, Supabase service-role key, and DB connection strings live only in Render environment variables and are never sent to the LLM or frontend bundle.
7. **LinkedIn Safety Compliance:** No scraping, no automated clicking, no stored LinkedIn credentials/cookies, no fabricated `REQUEST_SENT` states.

---

## 23. Free-Tier Deployment Architecture & Realistic Limitations

| Service | Tier | Key Limits (Approximate — verify at deploy time) | Operational Mitigation in Our Design |
|---|---|---|---|
| **Vercel** | Hobby (Free) | Personal/non-commercial use only; 100 GB Fast Data Transfer/mo; 1M edge requests/mo; 1 concurrent build; 120s proxy timeout; paused (no overage bill) if limit hit; 30-day non-aliased deploy retention. | Static Vite SPA build; API calls go directly to Render (not proxied through Vercel Functions). |
| **Render** | Free Web Service | **0.1 CPU, 512 MB RAM**; 750 free instance hours/mo per workspace; 5 GB outbound bandwidth/mo; **ephemeral local filesystem**; **spins down after 15 min idle** (~12–60s cold start). | Zero permanent files on disk (all in Supabase Storage); no `pandas` in MVP to stay under 512 MB RAM; frontend cold-start banner + Axios wake-up retry on `/health`; no Redis/Celery workers. |
| **Supabase** | Free | **500 MB DB per active project** (max 2 active); **auto-pauses after 7 days of inactivity** (1-year restore window); 1 GB Storage (50 MB max/file); 50,000 Auth MAUs; 5 GB egress/mo; Nano shared CPU (~0.5 GB RAM); **no daily automated backups**. | Keep raw files under 10 MB; prune old LangGraph checkpoints (>30 days); document manual `pg_dump` backup script; warn user about 7-day pause rule. |
| **Google Gemini API** | Free Tier | Strict RPM/TPM/RPD quotas vary by model; free-tier prompts may be subject to provider terms/rate limits; model availability can change. | Use deterministic extraction (zero LLM) for standard files; keep agent prompts compact with metadata discovery (only top-K capabilities injected); retry with exponential backoff on `429`. |

> **Important Supabase Pooler Note:** Use the **Session Pooler / Direct connection** (port `5432`) for **Alembic migrations** and **`langgraph-checkpoint-postgres`** (which relies on prepared statements/session behavior). If using the Transaction Pooler (port `6543`) for FastAPI, disable server-side prepared statements (`prepare_threshold=None` in `psycopg`). Free tiers are **not guaranteed permanently free or unlimited** and are unsuitable for strict uptime SLAs without upgrading.

---

## 24. Testing Strategy (Phase 1 & Phase 2)

### Phase 1 Tests

- **Auth & Isolation:** Valid JWT, expired JWT, wrong audience/issuer, tampered signature, cross-user document/student/match/connection/report access returning `404`/`403`.
- **Upload & Extraction:** Valid PDF text (PyMuPDF), PDF tables (pdfplumber), `.xlsx` (openpyxl), `.xls` (xlrd), oversized/disguised file rejection, incomplete row surfacing (never silently dropped).
- **College-First Matching (Critical):**
  - Exact normalized college match -> `MATCHED`.
  - Alias match (`"RVCE"`, `"R.V. College of Engineering"`, `"RVCE Bengaluru"`) -> `MATCHED` (`ALIAS_EXACT`).
  - **Two students named `"Rahul Kumar"`, one RVCE and one PES University** -> RVCE passes, PES rejected as `COLLEGE_MISMATCH` even if name/branch/year/company match!
  - Missing/unknown college -> `COLLEGE_UNVERIFIED` -> `MANUAL_REVIEW_REQUIRED`.
  - DB invariant test: attempting `INSERT` with `matching_decision = 'ELIGIBLE'` and `college_match_status = 'COLLEGE_MISMATCH'` **must raise PostgreSQL CHECK violation**.
  - DB trigger test: attempting `connection_status = 'REQUEST_SENT'` on mismatched college **must raise exception**.
- **Mutual Connection & Scenarios 1–3:** Unverified source -> `MUTUAL_CONNECTION_UNVERIFIED`; threshold miss -> `MUTUAL_CONNECTION_FAILED`; already connected -> `ALREADY_CONNECTED` (no duplicate); batch continues past failed records; idempotent rerun creates zero duplicates; fake `REQUEST_SENT` without confirmation blocked by DB constraint.
- **Excel Report:** All original columns preserved, all 12 statuses formatted properly, formula injection strings neutralized, downloadable via signed URL.

### Phase 2 Tests

- **Deterministic Stub LLM:** Offline pytest suite asserting exact tool calls, prompt context, and structured arguments with zero Gemini API quota used.
- **State & Isolation:** Two users on parallel threads cannot read or resume each other's checkpoints.
- **Dynamic UI Executor (Vitest + Playwright against local app ONLY):**
  - Same-route modal: on `/settings`, "Open API key creation" emits only `OPEN_MODAL`, no navigation.
  - Cross-route modal: on `/dashboard`, emits `NAVIGATE` -> waits for `useRegisterPageReady("/settings")` -> opens modal.
  - New dynamically registered capability discovered without touching `graph.py`.
  - Version mismatch caught safely without executing component.
  - Permission denied at execution time even if spoofed in prompt; human approval pause/resume verified.

---

## 25. Phase-by-Phase Implementation Roadmap

| Phase | Milestone | Core Deliverables | Exit Criteria |
|---|---|---|---|
| **Phase 0** *(Current)* | Architecture & DB Design | This `README.md` + `backend/requirements.txt` | **User approval + answers to Section 27** |
| **Phase 1A** | Application Foundation | Monorepo scaffold, FastAPI + SQLAlchemy + Alembic `0001`/`0002`, Supabase Auth (register/verify/login/reset), PyJWT middleware, protected React routes, AppShell | Auth flow works E2E; migrations run cleanly; isolation test passes |
| **Phase 1B** | Networking Engine | Upload API + Supabase Storage, PyMuPDF/pdfplumber/openpyxl/xlrd pipeline, review UI, normalization & college alias engine, college-first matcher, mutual checks, `LinkedInProvider` (HIL), connection workflow + status history, 4-sheet Excel report | Duplicate-name + college-mismatch + already-connected + Excel export all working E2E |
| **Phase 1C** | Phase 1 Test & Deploy | Full pytest/Vitest suite, security & RLS verification, Vercel + Render + Supabase deployment, smoke tests | Live Phase 1 URL verified with real 20-record sample file |
| **Phase 2A** | Agent Foundation | Gemini + LangGraph 8-node graph, 3 generic tools, Alembic `0003`, `AsyncPostgresSaver` checkpoints, conversation list/history UI | Agent answers context-aware queries & persists across refreshes |
| **Phase 2B** | Dynamic UI Engine | `capabilities` seed, manifest endpoint w/ ETag, React Component Registry, Zustand executor, same-route & cross-route modal flows, approval dialog, audit log viewer | Same-route & cross-route modal scenarios + permission re-check pass |
| **Phase 2C** | Final Test & Deploy | Stub-LLM agent suite, Playwright E2E UI tests, version-mismatch test, checkpoint cleanup, production deployment & docs | Complete portfolio-ready platform live on free tier |

---

## 26. Environment Variable Templates & Backend Requirements

Backend dependencies are saved in [`backend/requirements.txt`](backend/requirements.txt).

### `backend/.env.example` (no real secrets)

```env
APP_ENV=development
APP_NAME="RVCE Connect AI"
CORS_ORIGINS=http://localhost:5173

# Supabase PostgreSQL
# Session Pooler / Direct (port 5432) — used by Alembic & LangGraph checkpointer
DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
DATABASE_MIGRATION_URL=postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres

# Supabase Auth & Storage (BACKEND ONLY — NEVER put service_role key in frontend!)
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=replace-with-service-role-key
SUPABASE_JWT_AUDIENCE=authenticated
SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1
# Optional fallback if project uses legacy HS256 instead of JWKS:
SUPABASE_JWT_SECRET=
SUPABASE_DOCS_BUCKET=rvce-documents
SUPABASE_REPORTS_BUCKET=rvce-reports

# Upload limits
MAX_UPLOAD_SIZE_MB=10
SIGNED_URL_TTL_SECONDS=120

# Phase 2: Gemini & LangGraph
GEMINI_API_KEY=replace-with-gemini-api-key
GEMINI_MODEL=gemini-2.5-flash
LANGGRAPH_STRICT_MSGPACK=true
```

### `frontend/.env.example` (public client keys only)

```env
VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=replace-with-anon-publishable-key
VITE_API_BASE_URL=http://localhost:8000
```

---

## 27. Open Questions Requiring Your Confirmation

Before starting **Phase 1A**, please confirm the following decisions so we don't invent assumptions:

1. **Mutual-connection rule & threshold:** What should the default rule be (`AT_LEAST_ONE`, `MINIMUM_COUNT` with an exact number `N`, or `MANUAL_VERIFY`)? And when mutual count is unavailable (e.g., manual entry without count), should the candidate default to `MUTUAL_CONNECTION_UNVERIFIED` -> `MANUAL_REVIEW_REQUIRED` (recommended)?
2. **Candidate LinkedIn profile input for MVP:** Since unauthorized scraping is prohibited, should Phase 1B support **(a)** manual candidate form entry inside the review UI, **(b)** bulk CSV/Excel candidate import mapped by row/name, or **both**?
3. **Optional Gemini fallback for PDF extraction:** For messy/unstructured placement PDFs where PyMuPDF/pdfplumber fail to parse clean columns, should the app **(a)** ask the user before invoking Gemini (recommended to protect free-tier quota & privacy), or **(b)** invoke Gemini automatically when deterministic parsing finds low row quality?
4. **College alias governance:** Should only `admin` users add new global aliases to `college_aliases`, or may authenticated users submit aliases as `"pending review"` / auto-scoped?
5. **Initial Phase 2 registered UI capabilities:** Beyond the core networking pages and the `/settings` API key creation / notifications / profile modals mentioned in the spec, are there any other specific pages, tabs, or dialogs you want registered first?
6. **File deduplication behavior:** If a user uploads a file with the exact same `sha256_checksum` as a previous upload, should the API reject with `409 Conflict` linking to the existing document, or allow creating a fresh batch after explicit confirmation?
7. **Database design & DDL approval:** Do you approve the PostgreSQL schema, constraints, triggers, RLS policies, and Phase 0 architecture above so we can begin **Phase 1A**?
