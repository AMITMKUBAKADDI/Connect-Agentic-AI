"""Typed LangGraph state for RVCE Connect AI agent (Step 2.1)."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """Shared state passed through every LangGraph node."""

    user_id: str
    thread_id: str
    user_role: str
    user_permissions: list[str]
    mode: str  # "agent" (default: auto-execute) | "ask" (manual step-by-step guide only)
    current_page: str
    current_module: str | None
    messages: Annotated[list[BaseMessage], add_messages]
    discovered_capabilities: list[dict[str, Any]]
    selected_capability: dict[str, Any] | None
    frontend_actions: list[dict[str, Any]]
    domain_results: list[dict[str, Any]]
    pending_approval: dict[str, Any] | None
    audit_events: list[dict[str, Any]]
    tool_calls_trace: list[dict[str, Any]]
    final_response: str
