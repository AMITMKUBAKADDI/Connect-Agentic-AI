# Phase 2 Implementation Plan — Agentic AI & Dynamic UI Automation

> **Approach:** Incremental, learner-friendly rollout. We start with **ONE single tool (`discover_capabilities`)**, verify it end-to-end with tests and real Supabase persistence, and add tools + dynamic UI execution step by step.
>
> **Tip:** Press **`Ctrl+Shift+V`** in your IDE to view all Mermaid diagrams rendered cleanly inline.

---

## 1. Phase 2 High-Level Roadmap (Incremental Steps)

```mermaid
flowchart LR
    S1["Step 2.1 (NOW)\nDB Tables + Registry\nTool 1: discover_capabilities\nMinimal LangGraph + /agent/chat"]
    S2["Step 2.2\nTool 2: get_capability_details\nJSON Schema Inspection\nRoute Awareness Check"]
    S3["Step 2.3\nTool 3: execute_capability\nPermission Re-Check + Audit\nHuman Approval + Postgres Checkpointer"]
    S4["Step 2.4\nReact Component Registry\nUIActionExecutor (Zustand)\nAI Chat Drawer in AppShell"]
    S5["Step 2.5\nReal Domain Handlers\n(Matches, Stats, Reports)\nE2E Tests & Free-Tier Deploy"]

    S1 --> S2 --> S3 --> S4 --> S5
```

| Step | What We Add | Why This Order? |
|---|---|---|
| **Step 2.1 *(Now)*** | `0002` migration, Phase 2 ORM models, **Tool 1 (`discover_capabilities`)**, minimal 4-node LangGraph graph, `/capabilities/manifest`, `/agent/conversations`, `/agent/chat`, offline stub-LLM tests | Lets you master **one tool call** from DB → LangGraph → Gemini → HTTP response without overwhelming complexity. |
| **Step 2.2** | **Tool 2 (`get_capability_details`)**, `input_schema` validation, `current_page` vs `target_route` comparison | Teaches multi-step tool chaining (`discover` → `inspect`). |
| **Step 2.3** | **Tool 3 (`execute_capability`)**, `AsyncPostgresSaver` persistent checkpoints, double permission re-check, `interrupt()` human-approval pause/resume, `audit_logs` | Teaches safe agent execution, state persistence, and HITL approvals. |
| **Step 2.4** | `frontend/src/registry/componentRegistry.ts`, `uiActionExecutor.ts`, `useRegisterPageReady`, floating **AI Chat Drawer** | Connects agent `UIAction` JSON directly to live React pages, tabs & modals (same-route & cross-route). |
| **Step 2.5** | Approved read/action handlers (college-matched students, already-connected list, generate Excel report) + Playwright UI tests + Render/Vercel deploy | Delivers the complete LangSmith-like experience over your real networking data. |

---

## 2. Step 2.1 Architecture (Single Tool: `discover_capabilities`)

```mermaid
flowchart TB
    User["User Message\n(e.g. 'open my college settings')"] --> API["POST /api/v1/agent/chat\n(Bearer JWT verified -> user_id)"]
    API --> Conv["Load / Verify Thread Ownership\nagent_conversations (user_id scoped)"]
    Conv --> SaveUser["Save user message in\nagent_messages"]
    SaveUser --> Graph["LangGraph StateGraph (Step 2.1)"]

    subgraph LG["Minimal 4-Node Graph"]
        N1["1. context_init\nSet user_id, role, current_page"]
        N2["2. agent_model\nGemini decides whether to call\ndiscover_capabilities(query)"]
        N3["3. tool_discover_capabilities\nQuery public.capabilities\n(status='active' + permission filter)"]
        N4["4. finalize_response\nSave assistant reply + tool trace"]

        N1 --> N2
        N2 -->|"tool_call: discover_capabilities"| N3
        N3 -->|"ToolMessage (matching caps)"| N2
        N2 -->|"Final natural-language reply"| N4
    end

    N3 <--> DB[("Supabase PostgreSQL\npublic.capabilities\n(real app pages/tabs/modals)")]
    N4 --> SaveAsst["Save assistant message in\nagent_messages"]
    SaveAsst --> Resp["Return JSON:\n{ conversation_id, reply,\n  discovered_capabilities[], tool_calls[] }"]
```

---

## 3. Target Full LangGraph Flow (Built Gradually Across Steps 2.1 → 2.3)

```mermaid
stateDiagram-v2
    [*] --> context_init
    context_init --> intent_classify
    intent_classify --> discover_capabilities
    discover_capabilities --> select_capability : candidate found
    discover_capabilities --> response_generate : no match / clarify
    select_capability --> policy_gate : get_capability_details + args bound
    policy_gate --> human_approval : requires_confirmation = true
    human_approval --> policy_gate : POST /agent/approvals/{id}/decision
    policy_gate --> execute_capability : authorized & schema valid
    policy_gate --> response_generate : denied / version mismatch
    execute_capability --> generate_ui_action
    generate_ui_action --> response_generate
    response_generate --> [*]
```

---

## 4. Database Tables Added in Migration `0002_phase2_capabilities_and_agent`

```mermaid
erDiagram
    PROFILES ||--o{ AGENT_CONVERSATIONS : "owns"
    AGENT_CONVERSATIONS ||--o{ AGENT_MESSAGES : "contains"
    AGENT_CONVERSATIONS ||--o{ AGENT_PENDING_APPROVALS : "pauses for"
    CAPABILITIES ||--o{ CAPABILITY_VERSIONS : "snapshots"
    CAPABILITIES ||--o{ AGENT_PENDING_APPROVALS : "governs"
    CAPABILITIES ||--o{ AUDIT_LOGS : "referenced by"

    CAPABILITIES {
        text capability_id PK
        text name
        text description
        text module
        text page
        text route_path
        text action_type
        text target
        text component_id
        jsonb input_schema
        text_arr required_permissions
        text_arr keywords
        bool requires_confirmation
        text risk_level
        text status
        int version
    }
    AGENT_CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        text title
        text last_page
        text last_module
        text status
    }
    AGENT_MESSAGES {
        uuid id PK
        uuid conversation_id FK
        uuid user_id FK
        text role
        text content
        jsonb structured_payload
    }
```

> **Data Integrity Note:** No dummy student/profile data is ever seeded. Only **structural capability metadata** for our actual Phase 1 React pages, tabs, and modals (e.g., `/dashboard`, `/documents`, `/matching`, `/connections`, `/reports`, `/settings` tabs `profile` / `colleges` / `networking`, and `notifications-modal`) is registered — matching the exact UI we built (without the removed `Create API Key` dialog).

---

## 5. How the Single Tool Works (`discover_capabilities`)

### Input Schema
```json
{
  "query": "string — user search phrase, e.g. 'college aliases' or 'excel report'",
  "module": "optional string — filter by module ('documents', 'matching', 'connections', 'reports', 'settings')",
  "current_page": "optional string — e.g. '/settings' (boosts same-page actions!)",
  "limit": "integer (1..10, default 5)"
}
```

### Matching Logic (Free, Zero Vector DB Needed!)
1. Filter `public.capabilities` strictly to `status = 'active'`.
2. Score each capability using:
   - **Keyword match** (`keywords` array overlap with user query tokens)
   - **Text similarity** (`ILIKE` / PostgreSQL `pg_trgm` `similarity()` on `name` + `description`)
   - **Context boost** (`+0.15` when `route_path == current_page` so same-route tabs/modals rank first!)
3. Filter out capabilities requiring permissions the current user's role does not hold.
4. Return structured, typed results — **never** arbitrary SQL or code!

---

## 6. Same-Route vs Cross-Route Sequence (Built in Step 2.4)

```mermaid
sequenceDiagram
    participant U as User
    participant A as LangGraph Agent
    participant E as UIActionExecutor (Zustand)
    participant R as React Router
    participant P as Target Page

    Note over U,P: Same-route example: already on /settings -> "open colleges tab"
    U->>A: "Open colleges tab" (current_page="/settings")
    A-->>E: [ { SELECT_TAB, target: "colleges", route: "/settings" } ]
    E->>P: setSettingsTab("colleges") immediately (NO navigation!)

    Note over U,P: Cross-route example: on /dashboard -> "open notifications"
    U->>A: "Open notifications" (current_page="/dashboard")
    A-->>E: [ { NAVIGATE, "/settings" }, { OPEN_MODAL, "notifications-modal" } ]
    E->>E: Queue modal action for "/settings"
    E->>R: navigate("/settings")
    R->>P: Mount SettingsPage -> markRouteReady("/settings")
    E->>P: Flush queue -> openModal("notifications-modal")
```

---

## 7. Security Rules Enforced From Day 1 of Phase 2

1. **No arbitrary code execution:** Tools only read/write approved tables or emit registered `UIAction` types.
2. **Thread isolation:** `agent_conversations` and `agent_messages` are strictly filtered by `user_id == verified JWT sub` **and** protected by PostgreSQL RLS.
3. **Never fake LLM output:** When `GEMINI_API_KEY` is blank in `backend/.env`, `POST /api/v1/agent/chat` returns an honest `503 GEMINI_NOT_CONFIGURED`. Offline tests inject a deterministic **stub LLM**.
4. **Double permission check:** Permissions are checked during `discover_capabilities` **and** re-checked again during execution in Step 2.3.
5. **Secrets stay hidden:** `GEMINI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and DB URLs are never sent to the LLM or frontend.
6. **Auditability:** Every capability discovery/execution writes structured metadata into `agent_messages.structured_payload` (and `audit_logs` on actions).

---

## 8. File Layout for Phase 2 (Step 2.1 Files Marked `[NEW]`)

```text
backend/
├── alembic/versions/
│   └── 0002_phase2_capabilities_and_agent.py   [NEW] Tables, RLS + real UI capability metadata
├── app/
│   ├── db/models/
│   │   ├── agent.py                            [NEW] Capability, Conversation, Message, Approval
│   │   └── __init__.py                         [UPD] Export Phase 2 models
│   ├── schemas/
│   │   └── agent.py                            [NEW] Request/response DTOs
│   ├── agent/
│   │   ├── __init__.py                         [NEW]
│   │   ├── state.py                            [NEW] AgentState TypedDict
│   │   ├── discovery.py                        [NEW] Pure DB query + scoring for discover_capabilities
│   │   ├── tools.py                            [NEW] Tool 1: discover_capabilities (LangChain @tool)
│   │   ├── llm.py                              [NEW] Gemini factory (raises 503 if key missing)
│   │   └── graph.py                            [NEW] Minimal 4-node StateGraph (extensible for 2.2/2.3)
│   └── api/v1/
│       ├── agent.py                            [NEW] /capabilities/manifest & /agent/* endpoints
│       └── router.py                           [UPD] Mount agent & capabilities routers
└── tests/
    └── test_phase2_single_tool.py              [NEW] Offline stub-LLM + tool discovery tests
```

---

## 9. How to Enable Live Gemini Later

Add your free-tier key from https://aistudio.google.com/app/apikey to **`backend/.env`**:

```env
GEMINI_API_KEY=your-google-ai-studio-key
GEMINI_MODEL=gemini-2.5-flash
```

*(Never commit `backend/.env` or paste the key in chat.)*

---

## 10. Step 2.1 Verification Checklist

- [ ] Migration `0002_phase2_capabilities_and_agent` applied cleanly on Supabase PostgreSQL
- [ ] RLS confirmed enabled on all 5 new tables (`capabilities`, `capability_versions`, `agent_conversations`, `agent_messages`, `agent_pending_approvals`)
- [ ] Only real app UI capability metadata present (no dummy students/profiles, no `Create API Key`)
- [ ] Offline pytest passes: tool schema, keyword + context-boost scoring, permission filtering, stub-LLM LangGraph loop (`model → discover_capabilities → model → response`)
- [ ] `ruff check app tests alembic` passes with 0 errors
- [ ] Existing Phase 1 tests (`27/27`) still pass
