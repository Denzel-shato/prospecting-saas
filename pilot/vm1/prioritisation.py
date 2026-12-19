"""Transparent campaign prioritisation, separate from ICP qualification and reply prediction."""
from __future__ import annotations


def prioritise_company(company: dict) -> dict:
    """Deterministic triage score (0-100), not a probability of reply or commercial value."""
    score = 0
    reasons = []
    qualification = company.get("score") or {}
    tier = company.get("tier") or qualification.get("tier", "unknown")
    if tier == "strong":
        points = 40
    elif tier == "possible":
        points = 28
    elif tier == "weak":
        points = 10
    else:
        points = 0
    score += points
    if points:
        reasons.append({"factor": "ICP qualification", "points": points,
                        "detail": f"Company qualification tier is {tier}."})

    problem = qualification.get("problem_fit") or {}
    pf_tier = problem.get("tier", "unknown")
    pf_points = {"strong_signal": 25, "possible_signal": 16}.get(pf_tier, 0)
    score += pf_points
    if pf_points:
        reasons.append({"factor": "Operational problem evidence", "points": pf_points,
                        "detail": f"First-party operational friction tier is {pf_tier}."})

    opportunity = qualification.get("opportunity") or {}
    scope = opportunity.get("scope_class", "unknown")
    scope_points = {"multi_workstream_system": 15, "integration_project": 11,
                    "focused_improvement": 7}.get(scope, 0)
    score += scope_points
    if scope_points:
        reasons.append({"factor": "Potential project scope", "points": scope_points,
                        "detail": f"Evidence supports a {scope.replace('_', ' ')} hypothesis; not a quote."})

    people = company.get("decision_makers") or []
    if people:
        role = people[0].get("role_class")
        access_points = 15 if role == "founder_ceo" else 10 if role == "cto_eng" else 7
        score += access_points
        reasons.append({"factor": "Decision-maker visibility", "points": access_points,
                        "detail": "A named leader is attributable on a first-party page; current role and direct contact route still need confirmation."})
    elif company.get("decision_maker_outcome") in ("no_attributable_person_extracted", "named"):
        access_points = 4
        score += access_points
        reasons.append({"factor": "Decision-maker visibility", "points": access_points,
                        "detail": "People pages were reachable but no attributable target leader was extracted."})

    evidence = [e for e in company.get("evidence", [])
                if e.get("level") in ("source_supported", "corroborated", "user_verified")]
    source_count = len({e.get("source_url") for e in evidence if e.get("source_url")})
    evidence_points = min(5, source_count)
    score += evidence_points
    if evidence_points:
        reasons.append({"factor": "Evidence coverage", "points": evidence_points,
                        "detail": f"{source_count} first-party evidence page(s) support the profile."})

    score = min(100, score)
    band = "P1" if score >= 70 else "P2" if score >= 50 else "P3" if score >= 25 else "P4"
    return {
        "score": score,
        "band": band,
        "reasons": reasons,
        "qualification_tier": tier,
        "problem_fit_tier": pf_tier,
        "scope_class": scope,
        "decision_maker_visibility": "named" if people else "not_found",
        "reply_likelihood": {"status": "not_predicted", "probability": None,
                             "reason": "No calibrated outreach outcome dataset is available."},
        "commercial_target_fit": "unverified",
        "evidence_recency": "not_scored",
        "human_review_required": True,
        "limitations": [
            "This is a triage ranking, not a probability of reply or purchase.",
            "A named leader does not establish an email address or direct contact route.",
            "No budget, project value, urgency, or financial impact is inferred.",
            "Evidence publication dates are not consistently established, so recency is not scored.",
        ],
    }
