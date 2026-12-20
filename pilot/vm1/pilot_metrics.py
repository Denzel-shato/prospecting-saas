"""Aggregate discovery diagnostics. No prospect identities, excerpts or addresses."""
import json
import re
from collections import Counter
from pathlib import Path

CONSEQUENCE = re.compile(
    r"\b(?:we (?:sometimes |often )?(?:miss (?:calls|orders|appointments)|"
    r"have a backlog|struggle to keep up|cannot keep track|can't keep track)|"
    r"(?:we|our (?:team|customers?)) (?:experience|face) delays?|"
    r"(?:takes? (?:us|our team)|we spend) (?:\d+\s+)?(?:hours?|days?)|"
    r"(?:causes?|leads? to|results? in) (?:rework|delays?|duplicate (?:entries|orders)|errors?))\b",
    re.I,
)


def scope_check(signals):
    """Describe what merits a scoping question, never infer a buyer's budget."""
    impact = [s["id"] for s in signals if CONSEQUENCE.search(s["excerpt"])]
    multiple = len({s["value"] for s in signals}) > 1
    basis = ("consequence_to_verify" if impact else
             "multiple_workflows_to_verify" if multiple else "workflow_only")
    return {"basis": basis, "consequence_evidence_ids": impact, "budget": "unknown",
            "question": ("How often does this happen and what work or orders are affected?" if impact
                         else "How many records cross these systems and how are exceptions handled?" if multiple
                         else "Which parts require human judgement, and what does the remaining work cost?")}


def summarise(manifest, companies, report):
    sources = manifest["discovery_status"]
    blocked = sum(s["status"] == "blocked" for s in sources)
    attempted = len(companies)
    reached = sum(bool(c["homepage"]["ok"]) for c in companies)
    qualified = sum(c["score"]["disposition"] == "qualified" for c in companies)
    friction = sum(bool(c["score"]["problem_fit"].get("matched_problems")) for c in companies)
    published = sum(bool(c["contact_intelligence"]["public_business_inboxes"]) for c in companies)
    reviews = report["shortlist"]
    state = ("source_blocked" if blocked and blocked == len(sources) else
             "partial_source_failure" if blocked else "no_research" if not attempted else
             "no_reachable_sites" if not reached else "completed")
    return {
        "state": state, "mode": manifest["mode"], "paid_api_spend_usd": manifest["paid_api_spend_usd"],
        "raw": manifest["counts"]["discovered_raw"], "researched": attempted,
        "reachable": reached, "qualified": qualified, "problem_signal": friction,
        "published_inbox": published, "unsent_reviews": len(reviews),
        "reviews_per_100_researched": round(100 * len(reviews) / attempted, 2) if attempted else None,
        "review_cap_excluded": report["counts"].get("review_limit", 0),
        "research_only_hints": dict(Counter(h["category"] for c in companies
                                            for h in c.get("research_hints", []))),
        "first_hold_reasons": report["counts"],
        "scope_review_basis": dict(Counter(r.get("scope_basis", "unknown") for r in reviews)),
        "suppression_checked": report.get("suppression_checked", False),
    }


def from_run(directory):
    root = Path(directory)
    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))
    return summarise(read("manifest.json"), read("companies.json"), read("outreach/index.json"))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(from_run(parser.parse_args().run), indent=2))
