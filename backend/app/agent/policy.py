"""Step 2.3 Policy Gate: execution-time permission re-check, version check, JSON Schema validation & UIAction builder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import jsonschema

from app.agent.discovery import compute_planned_steps, user_has_permissions
from app.db.models.agent import Capability

UI_ACTION_TYPES = {
    "NAVIGATE",
    "OPEN_MODAL",
    "CLOSE_MODAL",
    "OPEN_DRAWER",
    "SELECT_TAB",
    "OPEN_PANEL",
    "DISPLAY_FORM",
}


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    outcome: str  # success | denied | pending_approval
    code: str
    reason: str
    ui_actions: list[dict[str, Any]] = field(default_factory=list)
    handler_key: str | None = None
    action_type: str | None = None
    pending_approval: dict[str, Any] | None = None
    audit_details: dict[str, Any] = field(default_factory=dict)


def build_ui_actions_for_capability(
    cap: Capability,
    *,
    current_page: str,
    arguments: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build ordered, validated UIAction instructions (same-route skips NAVIGATE)."""
    same_route, needs_navigation, _steps = compute_planned_steps(
        action_type=cap.action_type,
        route_path=cap.route_path,
        target=cap.target,
        current_page=current_page,
    )
    actions: list[dict[str, Any]] = []

    # Cross-route API_READ / API_WRITE capabilities also auto-navigate in Agent mode
    # (matching planned_steps 1:1; Ask mode never reaches here).
    if cap.action_type not in UI_ACTION_TYPES:
        if needs_navigation and cap.route_path:
            actions.append(
                {
                    "action_id": str(uuid4()),
                    "capability_id": cap.capability_id,
                    "capability_version": cap.version,
                    "action_type": "NAVIGATE",
                    "route_path": cap.route_path,
                    "target": cap.route_path,
                    "component_id": None,
                    "payload": {},
                }
            )
        return actions

    if cap.action_type == "NAVIGATE":
        if needs_navigation and cap.route_path:
            actions.append(
                {
                    "action_id": str(uuid4()),
                    "capability_id": cap.capability_id,
                    "capability_version": cap.version,
                    "action_type": "NAVIGATE",
                    "route_path": cap.route_path,
                    "target": cap.route_path,
                    "component_id": cap.component_id,
                    "payload": arguments,
                }
            )
        return actions

    # Cross-route target (tab / modal / drawer / panel / form) -> NAVIGATE first!
    if needs_navigation and cap.route_path:
        actions.append(
            {
                "action_id": str(uuid4()),
                "capability_id": cap.capability_id,
                "capability_version": cap.version,
                "action_type": "NAVIGATE",
                "route_path": cap.route_path,
                "target": cap.route_path,
                "component_id": None,
                "payload": {},
            }
        )

    actions.append(
        {
            "action_id": str(uuid4()),
            "capability_id": cap.capability_id,
            "capability_version": cap.version,
            "action_type": cap.action_type,
            "route_path": cap.route_path,
            "target": cap.target,
            "component_id": cap.component_id,
            "payload": arguments,
            "same_route": same_route,
        }
    )
    return actions


def evaluate_execution_policy(
    capabilities: list[Capability],
    *,
    capability_id: str,
    expected_version: int,
    arguments: dict[str, Any],
    user_permissions: list[str],
    current_page: str,
    bypass_confirmation: bool = False,
) -> PolicyDecision:
    """Re-verify EVERY rule at execution time (never rely on discovery alone!)."""
    target_id = capability_id.strip()
    cap = next((c for c in capabilities if c.capability_id == target_id), None)

    if cap is None:
        return PolicyDecision(
            allowed=False,
            outcome="denied",
            code="CAPABILITY_NOT_FOUND",
            reason=f"Capability '{target_id}' is not registered.",
            audit_details={"capability_id": target_id},
        )
    if cap.status != "active":
        return PolicyDecision(
            allowed=False,
            outcome="denied",
            code="CAPABILITY_INACTIVE",
            reason=f"Capability '{target_id}' is {cap.status} and cannot be executed.",
            audit_details={"capability_id": target_id, "status": cap.status},
        )
    if expected_version != cap.version:
        return PolicyDecision(
            allowed=False,
            outcome="denied",
            code="VERSION_MISMATCH",
            reason=(
                f"Version mismatch for '{target_id}': requested v{expected_version}, "
                f"but registry is on v{cap.version}. Re-run get_capability_details."
            ),
            audit_details={"requested_version": expected_version, "registry_version": cap.version},
        )
    if not user_has_permissions(list(cap.required_permissions or []), user_permissions):
        return PolicyDecision(
            allowed=False,
            outcome="denied",
            code="CAPABILITY_FORBIDDEN",
            reason=f"Insufficient permissions to execute '{target_id}'.",
            audit_details={"required_permissions": list(cap.required_permissions or [])},
        )

    schema = cap.input_schema or {"type": "object", "properties": {}, "additionalProperties": False}
    try:
        jsonschema.validate(instance=arguments, schema=schema)
    except jsonschema.ValidationError as exc:
        return PolicyDecision(
            allowed=False,
            outcome="denied",
            code="INVALID_ARGUMENTS",
            reason=f"Arguments failed schema validation: {exc.message}",
            audit_details={"validation_error": exc.message},
        )

    # Human-in-the-loop pause for sensitive capabilities
    if cap.requires_confirmation and not bypass_confirmation:
        return PolicyDecision(
            allowed=False,
            outcome="pending_approval",
            code="APPROVAL_REQUIRED",
            reason=f"Action '{cap.name}' requires your explicit approval before executing.",
            pending_approval={
                "capability_id": cap.capability_id,
                "name": cap.name,
                "version": cap.version,
                "risk_level": cap.risk_level,
                "proposed_arguments": arguments,
                "reason": f"Sensitive action ({cap.risk_level} risk) paused for user confirmation.",
            },
            audit_details={"version": cap.version, "risk_level": cap.risk_level},
        )

    ui_actions = build_ui_actions_for_capability(cap, current_page=current_page, arguments=arguments)
    return PolicyDecision(
        allowed=True,
        outcome="success",
        code="EXECUTED",
        reason=f"Executed capability '{cap.name}' (v{cap.version}).",
        ui_actions=ui_actions,
        handler_key=cap.handler_key,
        action_type=cap.action_type,
        audit_details={
            "version": cap.version,
            "action_type": cap.action_type,
            "handler_key": cap.handler_key,
            "ui_action_count": len(ui_actions),
        },
    )
