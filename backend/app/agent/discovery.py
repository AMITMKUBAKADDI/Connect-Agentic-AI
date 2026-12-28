"""Pure discovery & ranking logic for Tool 1: discover_capabilities."""

from __future__ import annotations

import re
from typing import Any

from app.db.models.agent import Capability

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Ignore filler/generic UI words so unrelated queries do not accidentally match
# capabilities like "Open Dashboard" just because both contain "open" or "page".
_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "at", "be", "can", "could", "do", "does", "for",
        "from", "get", "go", "has", "have", "how", "in", "into", "is", "it", "me",
        "my", "of", "on", "open", "or", "page", "please", "see", "show", "that",
        "the", "this", "to", "view", "want", "was", "we", "were", "what", "where",
        "which", "with", "would", "you", "your",
    }
)

# Minimum score (before same-route boost) required to consider a capability relevant.
MIN_RELEVANCE_SCORE = 0.5


def _tokenize(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= 2 and t not in _STOP_WORDS}


def user_has_permissions(required: list[str], granted: list[str]) -> bool:
    if not required:
        return True
    granted_set = set(granted)
    return all(perm in granted_set for perm in required)


def rank_capabilities(
    capabilities: list[Capability],
    *,
    query: str,
    user_permissions: list[str],
    module: str | None = None,
    current_page: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Rank active, permitted capabilities by keyword overlap + text match + same-route boost."""
    query_lower = query.lower().strip()
    query_tokens = _tokenize(query_lower)
    bounded_limit = max(1, min(10, limit))
    scored: list[tuple[float, dict[str, Any]]] = []

    for cap in capabilities:
        if cap.status != "active":
            continue
        if not user_has_permissions(list(cap.required_permissions or []), user_permissions):
            continue
        if module and cap.module.lower() != module.lower().strip():
            continue

        score = 0.0
        matched_terms: list[str] = []

        # Keyword overlap (strongest signal)
        kw_list = [k.lower() for k in (cap.keywords or [])]
        for kw in kw_list:
            if kw in query_lower:
                score += 1.0
                matched_terms.append(kw)
            else:
                kw_tokens = _tokenize(kw)
                overlap = kw_tokens & query_tokens
                if overlap:
                    score += 0.55 * len(overlap)
                    matched_terms.extend(sorted(overlap))

        # Name & description overlap
        name_tokens = _tokenize(cap.name)
        desc_tokens = _tokenize(cap.description)
        name_overlap = name_tokens & query_tokens
        desc_overlap = desc_tokens & query_tokens
        score += 0.5 * len(name_overlap)
        score += 0.2 * len(desc_overlap)

        # Require genuine semantic overlap BEFORE applying the same-route context boost,
        # otherwise unrelated queries on /dashboard would always return "Open Dashboard".
        if query_tokens and score < MIN_RELEVANCE_SCORE:
            continue

        # Context boost if capability lives on the user's current route
        same_route = bool(current_page and cap.route_path and cap.route_path.rstrip("/") == current_page.rstrip("/"))
        if same_route and score > 0:
            score += 0.25

        scored.append(
            (
                score,
                {
                    "capability_id": cap.capability_id,
                    "name": cap.name,
                    "description": cap.description,
                    "module": cap.module,
                    "page": cap.page,
                    "route_path": cap.route_path,
                    "action_type": cap.action_type,
                    "target": cap.target,
                    "component_id": cap.component_id,
                    "requires_confirmation": cap.requires_confirmation,
                    "risk_level": cap.risk_level,
                    "version": cap.version,
                    "same_route": same_route,
                    "score": round(score, 3),
                    "matched_terms": sorted(set(matched_terms)),
                },
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1]["capability_id"]))
    return [item[1] for item in scored[:bounded_limit]]


def compute_planned_steps(
    *,
    action_type: str,
    route_path: str | None,
    target: str,
    current_page: str | None,
) -> tuple[bool, bool, list[str]]:
    """Compute (same_route, needs_navigation, planned_steps) for transparent route-awareness."""
    norm_current = (current_page or "").rstrip("/")
    norm_target = (route_path or "").rstrip("/")
    same_route = bool(norm_target and norm_current and norm_target == norm_current)
    needs_navigation = bool(norm_target and not same_route)

    steps: list[str] = []
    if action_type == "NAVIGATE":
        if needs_navigation:
            steps.append(f"NAVIGATE: {route_path}")
        else:
            steps.append(f"ALREADY_ON_ROUTE: {route_path or target}")
        return same_route, needs_navigation, steps

    if needs_navigation:
        steps.append(f"NAVIGATE: {route_path}")
        steps.append(f"WAIT_FOR_ROUTE_READY: {route_path}")
    steps.append(f"{action_type}: {target}")
    return same_route, needs_navigation, steps


def get_capability_detail_record(
    capabilities: list[Capability],
    *,
    capability_id: str,
    user_permissions: list[str],
    current_page: str | None = None,
) -> dict[str, Any]:
    """Fetch full metadata, input_schema, and route-aware execution plan for one capability."""
    target_id = capability_id.strip()
    cap = next((c for c in capabilities if c.capability_id == target_id), None)

    if cap is None:
        return {"error": f"Capability '{target_id}' was not found.", "code": "CAPABILITY_NOT_FOUND"}
    if cap.status != "active":
        return {"error": f"Capability '{target_id}' is currently {cap.status}.", "code": "CAPABILITY_INACTIVE"}
    if not user_has_permissions(list(cap.required_permissions or []), user_permissions):
        return {
            "error": f"You do not have permission to inspect capability '{target_id}'.",
            "code": "CAPABILITY_FORBIDDEN",
        }

    same_route, needs_navigation, planned_steps = compute_planned_steps(
        action_type=cap.action_type,
        route_path=cap.route_path,
        target=cap.target,
        current_page=current_page,
    )

    return {
        "capability_id": cap.capability_id,
        "name": cap.name,
        "description": cap.description,
        "module": cap.module,
        "page": cap.page,
        "route_path": cap.route_path,
        "action_type": cap.action_type,
        "target": cap.target,
        "component_id": cap.component_id,
        "handler_key": cap.handler_key,
        "input_schema": cap.input_schema or {"type": "object", "properties": {}, "additionalProperties": False},
        "required_permissions": list(cap.required_permissions or []),
        "requires_confirmation": cap.requires_confirmation,
        "risk_level": cap.risk_level,
        "status": cap.status,
        "version": cap.version,
        "same_route": same_route,
        "needs_navigation": needs_navigation,
        "planned_steps": planned_steps,
    }
