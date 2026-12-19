"""Evidence-backed commercial opportunity hypotheses.

This module proposes a paid-work shape from verified operational-problem evidence.
It deliberately does NOT estimate budget, financial loss, urgency, buying intent or price.
A human must validate the workflow, scope, buyer, timing and commercial value.
"""
from __future__ import annotations

SCOPE_ORDER = ("focused_improvement", "integration_project", "multi_workstream_system")


def assess_opportunity(problem_fit: dict, *, target_floor_usd: int = 1500) -> dict:
    """Return a reviewable project hypothesis without fabricating commercial facts."""
    matched = problem_fit.get("matched_problems") or []
    categories = sorted({str(item.get("category")) for item in matched if item.get("category")})
    solutions = sorted({str(item.get("solution")) for item in matched if item.get("solution")})
    evidence_ids = sorted({str(eid) for item in matched for eid in item.get("evidence_ids", []) if eid})

    if not categories:
        scope = "unknown"
        hypothesis = None
        reason = "No configured, assertable first-party operational-friction evidence was found."
        review_questions = [
            "Can the business describe a recurring operational bottleneck?",
            "Who owns the affected workflow?",
            "What would improve if the problem were solved?",
        ]
    elif len(categories) == 1:
        scope = "focused_improvement"
        hypothesis = "A bounded workflow-automation or operational-process improvement."
        reason = "One distinct operational-friction category is evidenced; implementation scope is not yet known."
        review_questions = [
            "Which exact workflow and team are affected?",
            "How many people use the current process and how often?",
            "Which existing tools must the improvement work with?",
            "What measurable acceptance criteria would define success?",
        ]
    elif len(categories) == 2:
        scope = "integration_project"
        hypothesis = "A connected workflow and systems-integration project spanning two evidenced problem areas."
        reason = "Two distinct operational-friction categories are evidenced; integration complexity is unverified."
        review_questions = [
            "Which systems exchange data today, and which do not?",
            "What data, volume and exception cases must move between them?",
            "Who owns each affected workflow?",
            "What security, permissions and audit requirements apply?",
            "What measurable acceptance criteria would define success?",
        ]
    else:
        scope = "multi_workstream_system"
        hypothesis = "A multi-workstream operations solution combining workflow automation, integrations and/or custom software."
        reason = "Three or more distinct configured problem categories are evidenced; architecture and delivery scope remain unverified."
        review_questions = [
            "Map the end-to-end workflow and its owners.",
            "List all systems, integrations, users and data flows involved.",
            "Quantify transaction volumes, delays and exception handling with customer-supplied data.",
            "Identify permissions, audit, reliability and deployment requirements.",
            "Agree phased delivery boundaries and measurable acceptance criteria.",
        ]

    return {
        "scope_class": scope,
        "project_hypothesis": hypothesis,
        "problem_categories": categories,
        "solution_paths": solutions,
        "evidence_ids": evidence_ids,
        "evidence_basis": reason,
        "commercial_value": {
            "status": "not_assessed",
            "estimated_value_usd": None,
            "target_floor_usd": target_floor_usd,
            "target_fit": "unverified",
            "note": "The target floor is a campaign filter, not an estimate or claim about this prospect's budget or willingness to pay.",
        },
        "buyer_access": "unverified",
        "urgency": "unverified",
        "human_review_required": True,
        "review_questions": review_questions,
        "prohibited_inferences": [
            "budget or willingness to pay",
            "financial loss or savings",
            "urgency or purchase intent",
            "delivery effort, timeline or final price",
        ],
    }
