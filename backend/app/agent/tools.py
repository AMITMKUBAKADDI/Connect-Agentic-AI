"""Phase 2 Agent Tools (Step 2.3: discover + get_details + execute_capability)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.agent.discovery import get_capability_detail_record, rank_capabilities
from app.agent.policy import evaluate_execution_policy
from app.db.models.agent import Capability


class DiscoverCapabilitiesInput(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=200,
        description="Natural-language search phrase describing the page, tab, modal, or action the user wants.",
    )
    module: str | None = Field(
        default=None,
        max_length=60,
        description="Optional module filter: dashboard, documents, matching, connections, reports, or settings.",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of matching capabilities to return (1–10).",
    )


class GetCapabilityDetailsInput(BaseModel):
    capability_id: str = Field(
        min_length=3,
        max_length=80,
        description="Exact capability_id returned by discover_capabilities.",
    )


class ExecuteCapabilityInput(BaseModel):
    capability_id: str = Field(
        min_length=3,
        max_length=80,
        description="Exact capability_id verified via get_capability_details.",
    )
    expected_version: int = Field(
        ge=1,
        description="Exact integer version returned by get_capability_details (prevents stale execution).",
    )
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments strictly matching the capability's input_schema.",
    )


def build_discover_capabilities_tool(
    *,
    capabilities: list[Capability],
    user_permissions: list[str],
    current_page: str,
) -> StructuredTool:
    def _run_discover(query: str, module: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        return rank_capabilities(
            capabilities,
            query=query,
            user_permissions=user_permissions,
            module=module,
            current_page=current_page,
            limit=limit,
        )

    return StructuredTool.from_function(
        func=_run_discover,
        name="discover_capabilities",
        description=(
            "Search the RVCE Connect AI Capability Registry for approved pages, tabs, modals, "
            "or actions matching the user's request and current page context. Call this FIRST."
        ),
        args_schema=DiscoverCapabilitiesInput,
    )


def build_get_capability_details_tool(
    *,
    capabilities: list[Capability],
    user_permissions: list[str],
    current_page: str,
) -> StructuredTool:
    def _run_details(capability_id: str) -> dict[str, Any]:
        return get_capability_detail_record(
            capabilities,
            capability_id=capability_id,
            user_permissions=user_permissions,
            current_page=current_page,
        )

    return StructuredTool.from_function(
        func=_run_details,
        name="get_capability_details",
        description=(
            "Retrieve full metadata, input_schema, version, risk_level, requires_confirmation, "
            "and route-aware planned_steps for a selected capability_id."
        ),
        args_schema=GetCapabilityDetailsInput,
    )


def build_execute_capability_tool(
    *,
    capabilities: list[Capability],
    user_permissions: list[str],
    current_page: str,
    domain_runner: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
) -> StructuredTool:
    """Tool 3: Policy-checked execution for BOTH UI actions and real domain API handlers."""

    async def _run_execute(
        capability_id: str,
        expected_version: int,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        args = arguments or {}
        decision = evaluate_execution_policy(
            capabilities,
            capability_id=capability_id,
            expected_version=expected_version,
            arguments=args,
            user_permissions=user_permissions,
            current_page=current_page,
        )

        domain_result: dict[str, Any] | None = None
        if decision.allowed and decision.action_type in ("API_READ", "API_WRITE"):
            if not decision.handler_key or domain_runner is None:
                return {
                    "allowed": False,
                    "outcome": "denied",
                    "code": "HANDLER_NOT_REGISTERED",
                    "reason": f"No approved backend handler registered for '{capability_id}'.",
                    "capability_id": capability_id,
                    "ui_actions": [],
                    "domain_result": None,
                    "pending_approval": None,
                    "audit_details": decision.audit_details,
                }
            domain_result = await domain_runner(decision.handler_key, args)

        return {
            "allowed": decision.allowed,
            "outcome": decision.outcome,
            "code": decision.code,
            "reason": decision.reason,
            "capability_id": capability_id,
            "ui_actions": decision.ui_actions,
            "domain_result": domain_result,
            "pending_approval": decision.pending_approval,
            "audit_details": decision.audit_details,
        }

    return StructuredTool.from_function(
        coroutine=_run_execute,
        name="execute_capability",
        description=(
            "Execute an approved capability AFTER inspecting it with get_capability_details. "
            "Re-checks permissions, version, JSON Schema arguments, and confirmation rules. "
            "Emits validated UI actions OR executes approved networking read/report handlers."
        ),
        args_schema=ExecuteCapabilityInput,
    )
