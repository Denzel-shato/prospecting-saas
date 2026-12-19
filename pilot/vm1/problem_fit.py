"""Separate, explainable operational problem-fit scoring.

This dimension evaluates whether explicit first-party friction signals map to services
configured in an ICP. It is deliberately independent of company identity/qualification:
it never changes ScoreResult.total, tier, company_type or disposition.
"""
from __future__ import annotations

from .evidence import ASSERTABLE_LEVELS, Evidence

SUPPORTED_CATEGORIES = {
    "manual_data_handling",
    "integration_gap",
    "operational_delay_or_backlog",
}


def score_problem_fit(evidence: list[Evidence], policy: dict | None) -> dict:
    """Score distinct, configured operational problem categories once each.

    No evidence => unknown, not a negative. Evidence is a lead for human review,
    not proof of buying intent, loss, urgency, budget or willingness to pay.
    """
    if not policy:
        return {
            "score": None,
            "tier": "not_configured",
            "matched_problems": [],
            "solution_paths": [],
            "evidence_ids": [],
            "unknowns": ["problem-fit policy is not configured"],
            "note": "This dimension is separate from company qualification.",
        }

    by_category = {}
    for item in evidence:
        if item.claim_type != "signal:operational_friction" or item.level not in ASSERTABLE_LEVELS:
            continue
        by_category.setdefault(str(item.value), []).append(item)

    matched = []
    solution_paths = set()
    evidence_ids = []
    total = 0
    for signal in policy["signals"]:
        category = signal["category"]
        hits = by_category.get(category, [])
        if not hits:
            continue
        points = signal["points"]
        total += points
        solution_paths.add(signal["solution"])
        evidence_ids.extend(item.id for item in hits)
        matched.append({
            "category": category,
            "points": points,
            "solution": signal["solution"],
            "evidence_ids": [item.id for item in hits],
        })

    score = min(policy["cap_points"], total)
    if not matched:
        tier = "unknown"
        unknowns = ["no configured operational-friction category was evidenced"]
    elif score >= policy["strong_at"]:
        tier, unknowns = "strong_signal", []
    elif score >= policy["possible_at"]:
        tier, unknowns = "possible_signal", []
    else:
        tier, unknowns = "limited_signal", []

    return {
        "score": score if matched else None,
        "tier": tier,
        "matched_problems": matched,
        "solution_paths": sorted(solution_paths),
        "evidence_ids": evidence_ids,
        "unknowns": unknowns,
        "note": (
            "Evidence indicates a possible problem/service fit only. It does not establish "
            "purchase intent, financial loss, urgency, budget or willingness to pay."
        ),
    }
