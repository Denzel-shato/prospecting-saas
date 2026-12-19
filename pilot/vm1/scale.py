"""Evidence-based daily campaign capacity planning.

Only human-confirmed labels are used. No conversion rate is guessed or borrowed from generic benchmarks.
"""
from __future__ import annotations

from math import ceil

TARGET_SENDS_PER_DAY = 100
MIN_LABELS_PER_STAGE = 30

STAGES = (
    ("commercial_fit", "commercial_target_fit", None, "Commercial target fit"),
    ("buyer_access", "buyer_access_confirmed", "commercial_fit", "Buyer access"),
    ("contact_route", "contact_route_confirmed", "buyer_access", "Public business contact route"),
    ("email_verified", "email_verified", "contact_route", "Email verification"),
    ("jurisdiction", "jurisdiction_cleared", "email_verified", "Jurisdiction review"),
    ("recipient_type", "recipient_type_cleared", "jurisdiction", "Recipient type review"),
)


def _yes_no(value: str | None) -> bool:
    return (value or "").strip().lower() in ("y", "n")


def daily_capacity_plan(labels: dict[str, dict], target: int = TARGET_SENDS_PER_DAY,
                        minimum_per_stage: int = MIN_LABELS_PER_STAGE) -> dict:
    """Estimate assessed companies needed only when every conditional stage has enough labeled observations."""
    if target < 1 or minimum_per_stage < 1:
        raise ValueError("target and minimum_per_stage must be positive")

    rates = {}
    previous_positive: set[str] | None = None
    previous_key: str | None = None
    stages = []
    product = 1.0
    ready = True

    for stage_id, field, parent_id, label in STAGES:
        if parent_id is None:
            eligible = {domain for domain, row in labels.items() if _yes_no(row.get(field))}
        else:
            parent_field = dict((sid, f) for sid, f, _, _ in STAGES)[parent_id]
            eligible = {
                domain for domain, row in labels.items()
                if domain in (previous_positive or set())
                and _yes_no(row.get(field))
            }
        positive = {domain for domain in eligible if (labels[domain].get(field) or "").strip().lower() == "y"}
        denominator = len(eligible)
        numerator = len(positive)
        rate = numerator / denominator if denominator else None
        enough = denominator >= minimum_per_stage
        if not enough or rate is None or rate <= 0:
            ready = False
        elif ready:
            product *= rate
        stages.append({
            "id": stage_id, "label": label, "positive": numerator, "labeled": denominator,
            "rate": round(rate, 4) if rate is not None else None,
            "minimum_labels": minimum_per_stage, "sample_sufficient": enough,
        })
        rates[stage_id] = rate
        previous_positive = positive
        previous_key = stage_id

    projected = ceil(target / product) if ready and product > 0 else None
    return {
        "target_sendable_per_day": target,
        "stages": stages,
        "observed_joint_yield": round(product, 6) if ready else None,
        "estimated_assessed_needed_per_day": projected,
        "status": "measured_projection" if ready else "insufficient_human_labels",
        "minimum_labels_per_stage": minimum_per_stage,
        "interpretation": (
            "Projection uses this campaign's human-labeled conditional funnel only; it is not a guarantee and must be refreshed as outcomes change."
            if ready else
            "No defensible daily volume projection yet. Collect human-confirmed labels at every stage; missing values are unknown, not failures."
        ),
        "limitations": [
            "A 30-label minimum is a basic stability gate, not proof of statistical representativeness.",
            "Labels must describe actual, reviewed prospects and real contact/compliance checks.",
            "This estimates assessed-company throughput, not emails sent or replies received.",
            "Individual/batch approval, suppression checks, sender limits and send safeguards remain separate gates.",
        ],
    }
