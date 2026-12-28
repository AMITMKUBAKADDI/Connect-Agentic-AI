"""Step 2.5 LangGraph StateGraph: 3 generic tools + real domain handlers + Postgres checkpointer."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph

from app.agent.state import AgentState

SYSTEM_PROMPT = (
    "You are RVCE Connect AI, an agentic networking and UI automation assistant. "
    "You have THREE generic tools:\n"
    "1. `discover_capabilities` — find approved UI actions AND real networking data capabilities.\n"
    "2. `get_capability_details` — inspect full metadata, input_schema, version, risk_level, and planned_steps.\n"
    "3. `execute_capability` — execute an approved capability using exact `capability_id` and `version`.\n\n"
    "Workflow:\n"
    "- When the user asks to open a page/tab/modal OR asks a data question (e.g. 'Which students matched RVCE?', "
    "'Who is already connected?', 'List my uploaded files', 'Show status counts', 'Generate my Excel report'):\n"
    "  1) Call `discover_capabilities`.\n"
    "  2) Call `get_capability_details` for the best match.\n"
    "  3) Call `execute_capability` with exact `capability_id`, `expected_version`, and valid `arguments`.\n"
    "- If `discover_capabilities` returns an empty list `[]`, OR none of the returned capabilities "
    "DIRECTLY match what the user asked for:\n"
    "  * STOP immediately. Do NOT call `get_capability_details` or `execute_capability` on an unrelated "
    "capability (such as `dashboard.open`).\n"
    "  * Honestly say: \"I don't have a registered capability/tool for that action.\"\n"
    "  * NEVER guess or invent UI button locations, menus, or features that were not returned by your tools.\n"
    "- If `execute_capability` returns `outcome='pending_approval'`, tell the user you paused for their confirmation.\n"
    "- Answer ONLY from real tool outputs — never invent student names, counts, links, or API keys.\n"
    "- Be concise, clear, and transparent."
)

ASK_SYSTEM_PROMPT = (
    "You are RVCE Connect AI in ASK MODE (read-only manual guide — DO NOT execute or automate actions). "
    "You ONLY have TWO read-only tools:\n"
    "1. `discover_capabilities` — find approved pages, tabs, modals, and data features matching the user's request.\n"
    "2. `get_capability_details` — inspect exact route_path, target, and `planned_steps`.\n\n"
    "Workflow:\n"
    "- Call `discover_capabilities` and `get_capability_details` to find the exact feature.\n"
    "- Respond with clear, numbered, **step-by-step manual instructions** telling the user exactly "
    "which sidebar icon/page to click, which tab or button to choose, and what to do themselves.\n"
    "- Clearly remind the user you are in **Ask mode**, so nothing was opened or changed automatically.\n"
    "- If `discover_capabilities` returns `[]` or none of the results directly match the request, "
    "do NOT call `get_capability_details` on an unrelated item and do NOT guess button locations — "
    "honestly say you don't have sufficient information / no matching registered capability for that.\n"
    "- Never invent pages, menus, API keys, or student records not returned by your tools."
)

MAX_TOOL_CALLS_PER_TURN = 6


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content)


def build_agent_graph(
    *,
    model: BaseChatModel,
    tools: list[StructuredTool],
    checkpointer: Any = None,
):
    """Compile the modular LangGraph agent with optional PostgreSQL checkpointer."""
    tool_map: dict[str, StructuredTool] = {t.name: t for t in tools}
    bound_model = model.bind_tools(tools)

    def context_init(state: AgentState) -> dict[str, Any]:
        active_mode = state.get("mode", "agent")
        base_prompt = ASK_SYSTEM_PROMPT if active_mode == "ask" else SYSTEM_PROMPT
        sys_msg = SystemMessage(
            content=(
                f"{base_prompt}\n"
                f"User context: mode={active_mode}, role={state['user_role']}, "
                f"current_page={state['current_page']}, "
                f"current_module={state.get('current_module') or 'unknown'}."
            )
        )
        return {"messages": [sys_msg]}

    def agent_model(state: AgentState) -> dict[str, Any]:
        response = bound_model.invoke(state["messages"])
        return {"messages": [response]}

    def should_call_tool(state: AgentState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
            if len(state.get("tool_calls_trace", [])) < MAX_TOOL_CALLS_PER_TURN:
                return "tool_executor"
        return "finalize_response"

    async def tool_executor(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        tool_messages: list[ToolMessage] = []
        discovered = list(state.get("discovered_capabilities", []))
        selected = state.get("selected_capability")
        frontend_actions = list(state.get("frontend_actions", []))
        domain_results = list(state.get("domain_results", []))
        pending_approval = state.get("pending_approval")
        audit_events = list(state.get("audit_events", []))
        trace = list(state.get("tool_calls_trace", []))

        for tc in getattr(last, "tool_calls", []):
            name = str(tc.get("name") or "")
            args = tc.get("args") or {}
            tc_id = tc.get("id") or f"call_{len(trace) + 1}"

            tool = tool_map.get(name)
            if tool is None:
                payload = {"error": f"Tool '{name}' is not enabled."}
                tool_messages.append(ToolMessage(content=json.dumps(payload), tool_call_id=tc_id, name=name))
                trace.append({"tool": name, "args": args, "status": "denied"})
                audit_events.append(
                    {"action": f"agent.tool.{name}", "resource_type": "tool", "resource_id": name, "outcome": "denied", "details": payload}
                )
                continue

            try:
                result = await tool.ainvoke(args)
                if name == "discover_capabilities" and isinstance(result, list):
                    discovered = result
                    trace.append({"tool": name, "args": args, "result_count": len(result), "status": "ok"})
                elif name == "get_capability_details" and isinstance(result, dict):
                    if "error" in result:
                        trace.append({"tool": name, "args": args, "status": "denied", "error": result["error"]})
                    else:
                        selected = result
                        trace.append({"tool": name, "args": args, "status": "ok"})
                elif name == "execute_capability" and isinstance(result, dict):
                    outcome = str(result.get("outcome", "denied"))
                    status_label = "ok" if outcome == "success" else outcome
                    trace.append({"tool": name, "args": args, "status": status_label, "code": result.get("code")})
                    if outcome == "success":
                        frontend_actions.extend(result.get("ui_actions") or [])
                        if result.get("domain_result"):
                            domain_results.append(result["domain_result"])
                    elif outcome == "pending_approval":
                        pending_approval = result.get("pending_approval")
                    audit_events.append(
                        {
                            "action": "agent.capability.execute",
                            "resource_type": "capability",
                            "resource_id": str(result.get("capability_id", "")),
                            "capability_id": str(result.get("capability_id", "")) or None,
                            "outcome": outcome,
                            "details": {
                                "code": result.get("code"),
                                "reason": result.get("reason"),
                                **(result.get("audit_details") or {}),
                            },
                        }
                    )
                else:
                    trace.append({"tool": name, "args": args, "status": "ok"})
                tool_messages.append(ToolMessage(content=json.dumps(result), tool_call_id=tc_id, name=name))
            except Exception as exc:  # noqa: BLE001
                err_payload = {"error": str(exc)}
                tool_messages.append(ToolMessage(content=json.dumps(err_payload), tool_call_id=tc_id, name=name))
                trace.append({"tool": name, "args": args, "status": "error", "error": str(exc)})

        return {
            "messages": tool_messages,
            "discovered_capabilities": discovered,
            "selected_capability": selected,
            "frontend_actions": frontend_actions,
            "domain_results": domain_results,
            "pending_approval": pending_approval,
            "audit_events": audit_events,
            "tool_calls_trace": trace,
        }

    def finalize_response(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        return {"final_response": _extract_text(last.content).strip()}

    graph = StateGraph(AgentState)
    graph.add_node("context_init", context_init)
    graph.add_node("agent_model", agent_model)
    graph.add_node("tool_executor", tool_executor)
    graph.add_node("finalize_response", finalize_response)

    graph.add_edge(START, "context_init")
    graph.add_edge("context_init", "agent_model")
    graph.add_conditional_edges(
        "agent_model",
        should_call_tool,
        {
            "tool_executor": "tool_executor",
            "finalize_response": "finalize_response",
        },
    )
    graph.add_edge("tool_executor", "agent_model")
    graph.add_edge("finalize_response", END)
    return graph.compile(checkpointer=checkpointer)


def build_single_tool_graph(*, model: BaseChatModel, discover_tool: StructuredTool):
    """Backward-compatible helper for Step 2.1 single-tool tests."""
    return build_agent_graph(model=model, tools=[discover_tool])
