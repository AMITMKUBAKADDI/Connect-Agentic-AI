"""Offline deterministic tests for Phase 2 Step 2.1 (Single Tool: discover_capabilities)."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.agent.discovery import get_capability_detail_record, rank_capabilities
from app.agent.graph import build_agent_graph, build_single_tool_graph
from app.agent.llm import get_gemini_chat_model
from app.agent.policy import evaluate_execution_policy
from app.agent.tools import (
    build_discover_capabilities_tool,
    build_execute_capability_tool,
    build_get_capability_details_tool,
)
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.db.models.agent import Capability


def _sample_caps() -> list[Capability]:
    return [
        Capability(
            capability_id="documents.open",
            name="Open Documents & Upload",
            description="Upload PDF, .xlsx, or .xls placement sheets and review extracted rows.",
            module="documents",
            page="documents",
            route_path="/documents",
            action_type="NAVIGATE",
            target="/documents",
            component_id="documents-page",
            keywords=["upload", "excel", "pdf", "placement"],
            required_permissions=[],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=1,
        ),
        Capability(
            capability_id="settings.colleges.select_tab",
            name="Open Colleges & Aliases Tab",
            description="Switch to Colleges & Aliases tab inside Settings to add RVCE aliases.",
            module="settings",
            page="settings",
            route_path="/settings",
            action_type="SELECT_TAB",
            target="colleges",
            component_id="settings-tab-colleges",
            keywords=["college", "alias", "rvce"],
            required_permissions=[],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=1,
        ),
        Capability(
            capability_id="settings.notifications.open_modal",
            name="Open Notifications Dialog",
            description="Open the notification preferences modal on Settings.",
            module="settings",
            page="settings",
            route_path="/settings",
            action_type="OPEN_MODAL",
            target="notifications-modal",
            component_id="notifications-modal",
            keywords=["notifications", "alerts"],
            required_permissions=[],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=1,
        ),
        Capability(
            capability_id="admin.secret.panel",
            name="Admin Secret Panel",
            description="Admin-only capability for testing permission filtering.",
            module="admin",
            page="admin",
            route_path="/admin",
            action_type="NAVIGATE",
            target="/admin",
            component_id="admin-panel",
            keywords=["admin", "secret", "college"],
            required_permissions=["admin:all"],
            requires_confirmation=True,
            risk_level="high",
            status="active",
            version=1,
        ),
    ]


class StubToolCallingLLM(BaseChatModel):
    """Offline stub LLM simulating Gemini calling `discover_capabilities` then replying."""

    tool_name: str = "discover_capabilities"
    tool_args: dict[str, Any] = {"query": "college aliases"}

    @property
    def _llm_type(self) -> str:
        return "stub-tool-llm"

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        if not tool_msgs:
            ai = AIMessage(
                content="",
                tool_calls=[{"name": self.tool_name, "args": self.tool_args, "id": "tc-1"}],
            )
            return ChatResult(generations=[ChatGeneration(message=ai)])
        ai = AIMessage(content=f"Found capabilities: {tool_msgs[-1].content}")
        return ChatResult(generations=[ChatGeneration(message=ai)])


def test_rank_capabilities_boosts_same_route_and_filters_permissions():
    caps = _sample_caps()
    results = rank_capabilities(
        caps,
        query="college alias rvce",
        user_permissions=["ui:navigate"],
        current_page="/settings",
        limit=5,
    )
    ids = [r["capability_id"] for r in results]
    assert ids[0] == "settings.colleges.select_tab"
    assert results[0]["same_route"] is True
    # Admin-only capability must NOT leak to normal students!
    assert "admin.secret.panel" not in ids


async def test_single_tool_langgraph_loop_executes_discover_capabilities():
    caps = _sample_caps()
    tool = build_discover_capabilities_tool(
        capabilities=caps,
        user_permissions=["ui:navigate"],
        current_page="/settings",
    )
    graph = build_single_tool_graph(model=StubToolCallingLLM(), discover_tool=tool)
    state = await graph.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:t-1",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "current_page": "/settings",
            "current_module": "settings",
            "messages": [HumanMessage(content="Where can I add my college alias?")],
            "discovered_capabilities": [],
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert len(state["tool_calls_trace"]) == 1
    assert state["tool_calls_trace"][0]["tool"] == "discover_capabilities"
    assert state["tool_calls_trace"][0]["status"] == "ok"
    assert state["discovered_capabilities"][0]["capability_id"] == "settings.colleges.select_tab"
    assert "settings.colleges.select_tab" in state["final_response"]


async def test_single_tool_graph_blocks_unregistered_tool_calls():
    tool = build_discover_capabilities_tool(
        capabilities=_sample_caps(),
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    bad_llm = StubToolCallingLLM(tool_name="run_arbitrary_sql", tool_args={"sql": "DROP TABLE students"})
    graph = build_single_tool_graph(model=bad_llm, discover_tool=tool)
    state = await graph.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:t-2",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "current_page": "/dashboard",
            "current_module": "dashboard",
            "messages": [HumanMessage(content="drop tables")],
            "discovered_capabilities": [],
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert state["tool_calls_trace"][0]["status"] == "denied"
    assert state["discovered_capabilities"] == []


def test_gemini_factory_fails_honestly_without_api_key():
    s = Settings(app_env="test", gemini_api_key="")
    with pytest.raises(ServiceUnavailableError) as exc:
        get_gemini_chat_model(s)
    assert exc.value.code == "GEMINI_NOT_CONFIGURED"


class StubTwoToolChainLLM(BaseChatModel):
    """Offline stub simulating Gemini chaining Tool 1 (discover) -> Tool 2 (get_details) -> reply."""

    @property
    def _llm_type(self) -> str:
        return "stub-two-tool-llm"

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        if len(tool_msgs) == 0:
            ai = AIMessage(
                content="",
                tool_calls=[{"name": "discover_capabilities", "args": {"query": "notifications"}, "id": "tc-1"}],
            )
        elif len(tool_msgs) == 1:
            ai = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_capability_details",
                        "args": {"capability_id": "settings.notifications.open_modal"},
                        "id": "tc-2",
                    }
                ],
            )
        else:
            ai = AIMessage(content=f"Inspected plan: {tool_msgs[-1].content}")
        return ChatResult(generations=[ChatGeneration(message=ai)])


def test_planned_steps_same_route_vs_cross_route():
    caps = _sample_caps()
    same = get_capability_detail_record(
        caps,
        capability_id="settings.notifications.open_modal",
        user_permissions=["ui:navigate"],
        current_page="/settings",
    )
    assert same["same_route"] is True
    assert same["needs_navigation"] is False
    assert same["planned_steps"] == ["OPEN_MODAL: notifications-modal"]

    cross = get_capability_detail_record(
        caps,
        capability_id="settings.notifications.open_modal",
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    assert cross["same_route"] is False
    assert cross["needs_navigation"] is True
    assert cross["planned_steps"] == [
        "NAVIGATE: /settings",
        "WAIT_FOR_ROUTE_READY: /settings",
        "OPEN_MODAL: notifications-modal",
    ]


def test_get_capability_details_enforces_permissions_and_missing():
    caps = _sample_caps()
    denied = get_capability_detail_record(
        caps,
        capability_id="admin.secret.panel",
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    assert denied["code"] == "CAPABILITY_FORBIDDEN"

    missing = get_capability_detail_record(
        caps,
        capability_id="settings.api_key.open_modal",
        user_permissions=["ui:navigate"],
        current_page="/settings",
    )
    assert missing["code"] == "CAPABILITY_NOT_FOUND"


async def test_two_tool_langgraph_chain_discover_then_inspect():
    caps = _sample_caps()
    t1 = build_discover_capabilities_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard")
    t2 = build_get_capability_details_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard")
    graph = build_agent_graph(model=StubTwoToolChainLLM(), tools=[t1, t2])

    state = await graph.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:t-3",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "current_page": "/dashboard",
            "current_module": "dashboard",
            "messages": [HumanMessage(content="Open notifications")],
            "discovered_capabilities": [],
            "selected_capability": None,
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert [t["tool"] for t in state["tool_calls_trace"]] == [
        "discover_capabilities",
        "get_capability_details",
    ]
    assert all(t["status"] == "ok" for t in state["tool_calls_trace"])
    assert state["selected_capability"] is not None
    assert state["selected_capability"]["needs_navigation"] is True
    assert state["selected_capability"]["planned_steps"][0] == "NAVIGATE: /settings"


class StubThreeToolChainLLM(BaseChatModel):
    """Offline stub simulating Gemini chaining discover -> get_details -> execute_capability."""

    target_id: str = "settings.notifications.open_modal"
    version: int = 1

    @property
    def _llm_type(self) -> str:
        return "stub-three-tool-llm"

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        if len(tool_msgs) == 0:
            ai = AIMessage(
                content="",
                tool_calls=[{"name": "discover_capabilities", "args": {"query": "notifications"}, "id": "tc-1"}],
            )
        elif len(tool_msgs) == 1:
            ai = AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_capability_details", "args": {"capability_id": self.target_id}, "id": "tc-2"}
                ],
            )
        elif len(tool_msgs) == 2:
            ai = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "execute_capability",
                        "args": {"capability_id": self.target_id, "expected_version": self.version, "arguments": {}},
                        "id": "tc-3",
                    }
                ],
            )
        else:
            ai = AIMessage(content="Opened notifications modal.")
        return ChatResult(generations=[ChatGeneration(message=ai)])


def test_policy_gate_enforces_version_schema_permissions_and_confirmation():
    caps = _sample_caps()

    # Version mismatch blocked
    bad_ver = evaluate_execution_policy(
        caps,
        capability_id="settings.notifications.open_modal",
        expected_version=99,
        arguments={},
        user_permissions=["ui:navigate"],
        current_page="/settings",
    )
    assert bad_ver.allowed is False
    assert bad_ver.code == "VERSION_MISMATCH"

    # Extra unknown argument blocked by JSON Schema (additionalProperties: false)
    bad_args = evaluate_execution_policy(
        caps,
        capability_id="settings.notifications.open_modal",
        expected_version=1,
        arguments={"evil_sql": "DROP TABLE users"},
        user_permissions=["ui:navigate"],
        current_page="/settings",
    )
    assert bad_args.allowed is False
    assert bad_args.code == "INVALID_ARGUMENTS"

    # Re-checked permission blocks unauthorized execution
    forbidden = evaluate_execution_policy(
        caps,
        capability_id="admin.secret.panel",
        expected_version=1,
        arguments={},
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    assert forbidden.allowed is False
    assert forbidden.code == "CAPABILITY_FORBIDDEN"

    # Sensitive capability pauses for human approval even WITH admin permission
    paused = evaluate_execution_policy(
        caps,
        capability_id="admin.secret.panel",
        expected_version=1,
        arguments={},
        user_permissions=["admin:all"],
        current_page="/dashboard",
    )
    assert paused.allowed is False
    assert paused.outcome == "pending_approval"
    assert paused.pending_approval is not None
    assert paused.ui_actions == []


async def test_three_tool_chain_same_route_vs_cross_route_ui_actions():
    caps = _sample_caps()

    # Same route: /settings -> NO NAVIGATE emitted!
    g_same = build_agent_graph(
        model=StubThreeToolChainLLM(),
        tools=[
            build_discover_capabilities_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/settings"),
            build_get_capability_details_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/settings"),
            build_execute_capability_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/settings"),
        ],
    )
    res_same = await g_same.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:same",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "current_page": "/settings",
            "current_module": "settings",
            "messages": [HumanMessage(content="Open notifications")],
            "discovered_capabilities": [],
            "selected_capability": None,
            "frontend_actions": [],
            "domain_results": [],
            "pending_approval": None,
            "audit_events": [],
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert [a["action_type"] for a in res_same["frontend_actions"]] == ["OPEN_MODAL"]
    assert res_same["audit_events"][0]["outcome"] == "success"

    # Cross route: /dashboard -> emits NAVIGATE then OPEN_MODAL!
    g_cross = build_agent_graph(
        model=StubThreeToolChainLLM(),
        tools=[
            build_discover_capabilities_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard"),
            build_get_capability_details_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard"),
            build_execute_capability_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard"),
        ],
    )
    res_cross = await g_cross.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:cross",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "current_page": "/dashboard",
            "current_module": "dashboard",
            "messages": [HumanMessage(content="Open notifications")],
            "discovered_capabilities": [],
            "selected_capability": None,
            "frontend_actions": [],
            "domain_results": [],
            "pending_approval": None,
            "audit_events": [],
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert [a["action_type"] for a in res_cross["frontend_actions"]] == ["NAVIGATE", "OPEN_MODAL"]


async def test_domain_handler_execution_and_approval_pause():
    domain_caps = [
        Capability(
            capability_id="networking.list_college_matched_students",
            name="List College-Matched Students",
            description="Return students whose college matched.",
            module="matching",
            page="matching",
            route_path="/matching",
            action_type="API_READ",
            target="matches.college_matched",
            handler_key="list_college_matched_students",
            input_schema={"type": "object", "properties": {"college_query": {"type": "string"}}, "additionalProperties": False},
            required_permissions=["networking:read"],
            keywords=["matched", "rvce"],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=1,
        ),
        Capability(
            capability_id="networking.generate_excel_report",
            name="Generate Excel Report",
            description="Create a new 4-sheet Excel report.",
            module="reports",
            page="reports",
            route_path="/reports",
            action_type="API_WRITE",
            target="reports.generate_excel",
            handler_key="generate_excel_report",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            required_permissions=["networking:read"],
            keywords=["report", "excel"],
            requires_confirmation=True,
            risk_level="medium",
            status="active",
            version=1,
        ),
    ]

    called: list[tuple[str, dict]] = []

    async def fake_runner(handler_key: str, args: dict) -> dict:
        called.append((handler_key, args))
        return {"handler": handler_key, "count": 0, "students": []}

    exec_tool = build_execute_capability_tool(
        capabilities=domain_caps,
        user_permissions=["networking:read"],
        current_page="/dashboard",
        domain_runner=fake_runner,
    )

    # API_READ executes real domain runner directly
    r_read = await exec_tool.ainvoke(
        {
            "capability_id": "networking.list_college_matched_students",
            "expected_version": 1,
            "arguments": {"college_query": "RVCE"},
        }
    )
    assert r_read["outcome"] == "success"
    assert r_read["domain_result"]["handler"] == "list_college_matched_students"
    assert called == [("list_college_matched_students", {"college_query": "RVCE"})]

    # API_WRITE with requires_confirmation=True MUST pause without calling runner!
    r_write = await exec_tool.ainvoke(
        {
            "capability_id": "networking.generate_excel_report",
            "expected_version": 1,
            "arguments": {},
        }
    )
    assert r_write["outcome"] == "pending_approval"
    assert r_write["domain_result"] is None
    assert len(called) == 1  # runner was NOT invoked before human approval!


async def test_ask_mode_blocks_execute_capability():
    """In Ask mode, Tool 3 (execute_capability) is NOT bound -> zero automation possible."""
    caps = _sample_caps()
    read_only_tools = [
        build_discover_capabilities_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard"),
        build_get_capability_details_tool(capabilities=caps, user_permissions=["ui:navigate"], current_page="/dashboard"),
    ]
    graph = build_agent_graph(model=StubThreeToolChainLLM(), tools=read_only_tools)
    state = await graph.ainvoke(
        {
            "user_id": "u-1",
            "thread_id": "u-1:ask",
            "user_role": "student",
            "user_permissions": ["ui:navigate"],
            "mode": "ask",
            "current_page": "/dashboard",
            "current_module": "dashboard",
            "messages": [HumanMessage(content="Open notifications")],
            "discovered_capabilities": [],
            "selected_capability": None,
            "frontend_actions": [],
            "domain_results": [],
            "pending_approval": None,
            "audit_events": [],
            "tool_calls_trace": [],
            "final_response": "",
        }
    )
    assert state["frontend_actions"] == []
    assert state["domain_results"] == []
    # Even if LLM tried calling execute_capability, Ask mode denied it!
    exec_traces = [t for t in state["tool_calls_trace"] if t["tool"] == "execute_capability"]
    assert len(exec_traces) == 1
    assert exec_traces[0]["status"] == "denied"
