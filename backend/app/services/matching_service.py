"""College-first student matching engine (Priority 1: College -> Priority 2: Mutual -> Priority 3: Signals)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.services.normalization_service import normalize_college_name, normalize_student_name


@dataclass(frozen=True)
class CollegeResolution:
    college_id: UUID | None
    canonical_name: str | None
    normalized_input: str
    method: str  # EXACT_NORMALIZED | ALIAS_EXACT | NONE | UNAVAILABLE


@dataclass(frozen=True)
class CollegeMatchEvaluation:
    status: str  # MATCHED | COLLEGE_MISMATCH | COLLEGE_UNVERIFIED
    method: str  # EXACT_NORMALIZED | ALIAS_EXACT | MANUAL_CONFIRMED | NONE | UNAVAILABLE
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MutualCheckEvaluation:
    check_status: str  # PASSED | MUTUAL_CONNECTION_FAILED | MUTUAL_CONNECTION_UNVERIFIED
    reason: str
    evidence: dict[str, Any] = field(default_factory=dict)


def resolve_college_in_lookup(
    raw_college_name: str | None,
    *,
    canonical_map: dict[str, tuple[UUID, str]],
    alias_map: dict[str, tuple[UUID, str]],
) -> CollegeResolution:
    """Resolve a raw college string against exact normalized canonical names & approved aliases."""
    norm = normalize_college_name(raw_college_name)
    if not norm:
        return CollegeResolution(college_id=None, canonical_name=None, normalized_input="", method="UNAVAILABLE")

    if norm in canonical_map:
        cid, cname = canonical_map[norm]
        return CollegeResolution(college_id=cid, canonical_name=cname, normalized_input=norm, method="EXACT_NORMALIZED")

    if norm in alias_map:
        cid, cname = alias_map[norm]
        return CollegeResolution(college_id=cid, canonical_name=cname, normalized_input=norm, method="ALIAS_EXACT")

    return CollegeResolution(college_id=None, canonical_name=None, normalized_input=norm, method="NONE")


def evaluate_college_match(
    *,
    student_college_raw: str | None,
    candidate_college_raw: str | None,
    student_resolved_id: UUID | None = None,
    candidate_resolved_id: UUID | None = None,
    canonical_map: dict[str, tuple[UUID, str]],
    alias_map: dict[str, tuple[UUID, str]],
) -> CollegeMatchEvaluation:
    """Priority 1 (MANDATORY): Verify college match before ANY other identity signal."""
    s_res = resolve_college_in_lookup(student_college_raw, canonical_map=canonical_map, alias_map=alias_map)
    c_res = resolve_college_in_lookup(candidate_college_raw, canonical_map=canonical_map, alias_map=alias_map)

    s_id = student_resolved_id or s_res.college_id
    c_id = candidate_resolved_id or c_res.college_id

    base_evidence = {
        "student_original": student_college_raw,
        "student_normalized": s_res.normalized_input,
        "student_canonical": s_res.canonical_name,
        "candidate_original": candidate_college_raw,
        "candidate_normalized": c_res.normalized_input,
        "candidate_canonical": c_res.canonical_name,
    }

    # Missing college info on either side -> NEVER auto-match
    if not s_res.normalized_input or not c_res.normalized_input:
        return CollegeMatchEvaluation(
            status="COLLEGE_UNVERIFIED",
            method="UNAVAILABLE",
            evidence={**base_evidence, "reason": "Missing college name on placement record or candidate profile."},
        )

    # Both resolved to canonical college master IDs
    if s_id is not None and c_id is not None:
        if s_id == c_id:
            method = (
                "EXACT_NORMALIZED"
                if (s_res.method == "EXACT_NORMALIZED" and c_res.method == "EXACT_NORMALIZED")
                else "ALIAS_EXACT"
            )
            return CollegeMatchEvaluation(
                status="MATCHED",
                method=method,
                evidence={**base_evidence, "matched_college_id": str(s_id)},
            )
        return CollegeMatchEvaluation(
            status="COLLEGE_MISMATCH",
            method="NONE",
            evidence={**base_evidence, "reason": "Canonical colleges differ; candidate rejected despite any name match."},
        )

    # Neither or only one resolved in master table -> compare normalized strings strictly
    if s_res.normalized_input == c_res.normalized_input:
        return CollegeMatchEvaluation(
            status="MATCHED",
            method="EXACT_NORMALIZED",
            evidence={**base_evidence, "note": "Exact normalized college string match."},
        )

    # If one is resolved to a known college and the other is unknown -> unverified (do not guess)
    if (s_id is not None) != (c_id is not None):
        return CollegeMatchEvaluation(
            status="COLLEGE_UNVERIFIED",
            method="UNAVAILABLE",
            evidence={**base_evidence, "reason": "One college name is not yet registered in colleges/aliases; manual review required."},
        )

    # Both unresolved strings are clearly different -> reject as mismatch
    return CollegeMatchEvaluation(
        status="COLLEGE_MISMATCH",
        method="NONE",
        evidence={**base_evidence, "reason": "Normalized college names do not match."},
    )


def evaluate_mutual_connection_rule(
    *,
    rule_type: str,
    min_mutual_connections: int | None,
    mutual_count: int | None,
    data_source: str,
) -> MutualCheckEvaluation:
    """Priority 2: Apply user's CONFIGURED mutual-connection rule (never invent a threshold!)."""
    if rule_type == "UNCONFIGURED":
        return MutualCheckEvaluation(
            check_status="MUTUAL_CONNECTION_UNVERIFIED",
            reason="Mutual-connection rule is not configured yet in user settings.",
            evidence={"rule_type": rule_type, "data_source": data_source},
        )

    if rule_type == "BYPASS_WITH_CONFIRMATION":
        return MutualCheckEvaluation(
            check_status="PASSED",
            reason="User configured manual bypass with confirmation for mutual-connection check.",
            evidence={"rule_type": rule_type, "data_source": data_source if data_source != "unavailable" else "manual_verified"},
        )

    if rule_type == "MANUAL_VERIFY":
        if data_source in ("manual_verified", "user_declared") and mutual_count is not None:
            return MutualCheckEvaluation(
                check_status="PASSED",
                reason="Mutual connection manually verified by user.",
                evidence={"rule_type": rule_type, "mutual_count": mutual_count, "data_source": data_source},
            )
        return MutualCheckEvaluation(
            check_status="MUTUAL_CONNECTION_UNVERIFIED",
            reason="Requires manual verification of mutual connections.",
            evidence={"rule_type": rule_type, "data_source": data_source},
        )

    # Count-based rules require verified/declared count
    if data_source == "unavailable" or mutual_count is None:
        return MutualCheckEvaluation(
            check_status="MUTUAL_CONNECTION_UNVERIFIED",
            reason="Mutual-connection count is unavailable; cannot assume check passed.",
            evidence={"rule_type": rule_type, "data_source": data_source},
        )

    threshold = 1 if rule_type == "AT_LEAST_ONE" else (min_mutual_connections or 1)
    if mutual_count >= threshold:
        return MutualCheckEvaluation(
            check_status="PASSED",
            reason=f"Mutual connections ({mutual_count}) meet configured threshold (>= {threshold}).",
            evidence={"rule_type": rule_type, "threshold": threshold, "mutual_count": mutual_count, "data_source": data_source},
        )
    return MutualCheckEvaluation(
        check_status="MUTUAL_CONNECTION_FAILED",
        reason=f"Mutual connections ({mutual_count}) below configured threshold (>= {threshold}).",
        evidence={"rule_type": rule_type, "threshold": threshold, "mutual_count": mutual_count, "data_source": data_source},
    )


def evaluate_secondary_signals(
    *,
    student_name: str,
    candidate_name: str,
    student_branch: str | None,
    candidate_branch: str | None,
    student_grad_year: int | None,
    candidate_grad_year: int | None,
    student_company: str | None,
    candidate_company: str | None,
) -> dict[str, Any]:
    """Priority 3: Transparent identity evidence — NEVER overrides college mismatch."""
    s_name_n = normalize_student_name(student_name)
    c_name_n = normalize_student_name(candidate_name)

    def opt_match(a: str | None, b: str | None) -> bool | None:
        if not a or not b:
            return None
        return normalize_college_name(a) == normalize_college_name(b)

    year_match: bool | None = None
    if student_grad_year is not None and candidate_grad_year is not None:
        year_match = student_grad_year == candidate_grad_year

    return {
        "name_match": bool(s_name_n and c_name_n and s_name_n == c_name_n),
        "branch_match": opt_match(student_branch, candidate_branch),
        "graduation_year_match": year_match,
        "company_match": opt_match(student_company, candidate_company),
    }


def decide_match_outcome(
    *,
    college_eval: CollegeMatchEvaluation,
    mutual_eval: MutualCheckEvaluation | None = None,
) -> tuple[str, str]:
    """Compute final identity matching_decision strictly respecting college-first priority."""
    if college_eval.status == "COLLEGE_MISMATCH":
        return "COLLEGE_MISMATCH", college_eval.evidence.get(
            "reason", "Candidate college does not match placement record."
        )
    if college_eval.status == "COLLEGE_UNVERIFIED":
        return "COLLEGE_UNVERIFIED", college_eval.evidence.get(
            "reason", "College could not be verified; sent for manual review."
        )

    # College MATCHED — evaluate Priority 2 (mutual connections)
    if mutual_eval is None:
        return "MUTUAL_CONNECTION_UNVERIFIED", "College matched; mutual-connection verification not yet performed."
    if mutual_eval.check_status == "MUTUAL_CONNECTION_FAILED":
        return "MUTUAL_CONNECTION_FAILED", mutual_eval.reason
    if mutual_eval.check_status == "MUTUAL_CONNECTION_UNVERIFIED":
        return "MUTUAL_CONNECTION_UNVERIFIED", mutual_eval.reason

    return "ELIGIBLE", "College matched and configured mutual-connection rule satisfied; awaiting user approval."
