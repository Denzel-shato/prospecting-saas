"""Problem-led research with human commercial review. No delivery integration."""
import argparse
import json
import os
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from urllib.parse import urlsplit

from .canon import canonical_domain, is_first_party_candidate
from .context import NON_SELF_KINDS, page_kind
from .operations import research_hints
from .problem_first import STALE, TEMPORARY, page, screen
from .problem_search import search
from .scan_metrics import ObservedFetcher, report as metrics
from .semantic_review import ANALYST, VETO, assess_pages, decide

PHRASES = (
    '"our website is not linked" inventory',
    '"our website does not reflect" inventory',
    '"we spend hours" orders',
    '"we cannot respond to all" requests',
    '"we have to manually" orders',
    '"due to double bookings" reservations',
    '"we are unable to" "stock levels" orders',
)
IMPACT = """Does this specific text report an actual recurring consequence for this
business such as rework, missed sales, delays, repeated stock checks, or duplicate
bookings? Answer No for speculation, hypothetical risks, or generic policy statements."""
ALTERNATIVE = """Is the passage merely describing an intentional policy, a one-off event,
a staffing shortage or physical capacity limitation without a concrete systems problem?"""
ANGLES = (
    (r"inventory|stock|sold out", "stock synchronisation",
     "How many availability checks or order reversals happen each month?",
     "Check for an existing connector between the point of sale and storefront."),
    (r"bookings?|calendar|appointments?|reservation", "booking reconciliation",
     "How often do calendars disagree and how much staff time goes into correcting them?",
     "Check whether the existing scheduler supports shared availability."),
    (r"orders?|invoices?|billing|spreadsheet", "order and billing handoffs",
     "Which fields get re-entered, at what monthly volume, and how often do errors need correction?",
     "Check whether a native import or accounting integration covers the workflow."),
    (r".", "intake and routing",
     "How many requests go unanswered or need manual routing each month?",
     "Check whether existing inbox or CRM rules would suffice."),
)


def commercial_review(text, judge):
    _, angle, question, alternative = next(a for a in ANGLES if re.search(a[0],text,re.I))
    consequence = judge(IMPACT,text) is True
    objection = judge(ALTERNATIVE,text) is not False
    return dict(hypothesis=angle, question=question, cheaper_option=alternative,
                model_suggests_consequence=consequence, policy_or_capacity_concern=objection,
                priority="inspect_first" if consequence and not objection else "hold",
                target_floor_usd=1500, budget="unknown", commercial_fit="unverified",
                payback_question="Would the net benefit exceed $125 per month over 12 months? Verify with the buyer.")


def exclusion(row, excluded):
    url = row["url"]
    domain = canonical_domain(url)
    if not is_first_party_candidate(domain):
        return "unsupported_domain"
    if domain in excluded:
        return "prior_domain"
    parts = urlsplit(url)
    if parts.scheme != "https":
        return "non_https"
    if parts.username is not None or parts.query or parts.fragment:
        return "url_components"
    if (page_kind(url) in NON_SELF_KINDS and parts.path.rstrip("/") not in
            {"/customer-service","/pages/customer-service"}):
        return "page_context"
    if TEMPORARY.search(parts.path+" "+row["excerpt"]):
        return "temporary"
    if VETO.search(row["excerpt"]) or STALE.search(row["excerpt"]):
        return "historical_or_veto"
    return None


def eligible(row, excluded):
    return exclusion(row, excluded) is None


def relevance(text):
    # Prioritise consequences and recurring work, without making wording an eligibility gate.
    patterns = (r"\b(our|we)\b", r"\b(manually|each|every|daily|weekly|hours)\b",
                r"\b(inventory|orders?|appointments?|records?|calls?|systems?)\b",
                r"\b(delays?|refunds?|duplicate|missed|errors?|availability|cannot|not linked)\b")
    return sum(bool(re.search(pattern, text, re.I)) for pattern in patterns)


def shortlist(rows, judge, excluded, budget, deferred=None):
    # Rotate across query families so the first successful query cannot consume the run.
    buckets = defaultdict(deque)
    def order(row):
        date = str(row.get("archive_timestamp") or "")[:8]
        recency = int(date) if re.fullmatch(r"[0-9]{8}", date) else 0
        return (-int(bool(screen([row])[0])), -relevance(row["excerpt"]), -recency,
                row["url"], row["query"], row["excerpt"])

    # Choose the best cross-query representative before spending one inference per domain.
    best = {}
    for row in rows:
        if eligible(row, excluded):
            key = canonical_domain(row["url"])
            if key not in best or order(row) < order(best[key]):
                best[key] = row
    for row in best.values():
        buckets[row["query"]].append(row)

    queue = deque(deque(sorted(group, key=lambda row: order(row)[:3])) for group in buckets.values())
    seen, selected, counts = set(), [], Counter()
    while queue and len(seen)<budget:
        bucket = queue.popleft()
        row = bucket.popleft()
        if bucket:
            queue.append(bucket)
        domain = canonical_domain(row["url"])
        if domain in seen:
            continue
        seen.add(domain)
        excerpt = row["excerpt"][:500]
        rule = bool(screen([row])[0])
        model = judge(ANALYST,excerpt) is True
        counts["both" if rule and model else "rule_only" if rule else "model_only" if model else "neither"] += 1
        if rule or model:
            selected.append(dict(domain=domain, url=row["url"], query=row["query"],
                                 model_match=model, rule_match=rule))
    if deferred is not None:
        for bucket in queue:
            for row in bucket:
                if canonical_domain(row["url"]) not in seen:
                    deferred.append(row)
    return sorted(selected,key=lambda c: -(int(c["model_match"])+int(c["rule_match"]))),dict(counts)


def verify(candidate, fetcher, judge):
    domain = candidate["domain"]
    snap = page(fetcher,candidate["url"],domain)
    if snap is None:
        return dict(candidate,status="unreachable",failure=getattr(fetcher,"failure_code", "unknown"))
    if TEMPORARY.search(urlsplit(snap.url).path):
        return dict(candidate,status="temporary_hold")
    assessment = assess_pages(domain,[snap],judge,limit=5,passage_rank=relevance)
    evidence = []
    for hint in research_hints(domain,[snap]):
        if hint["category"] != "manual_approval":
            evidence.append(hint)
    evidence.extend(assessment["findings"])
    valid = [e for e in evidence if not any(rx.search(e["excerpt"]) for rx in (VETO,STALE,TEMPORARY))]
    candidate = dict(candidate, passage_counts=assessment["decisions"],
                     eligible_passages=assessment["eligible"], raw_evidence=len(evidence),
                     valid_evidence=len(valid))
    if not valid:
        return dict(candidate,status="no_live_evidence",passages=assessment["examined"])
    source = max(valid, key=lambda e: relevance(e["excerpt"]))
    text = source["excerpt"]
    review = commercial_review(text, judge)
    reasons = []
    if not review["model_suggests_consequence"]:
        reasons.append("impact_not_recognised")
    if review["policy_or_capacity_concern"]:
        reasons.append("policy_or_capacity")
    verdict = "investigate" if source["category"] == "model_hypothesis" else decide(text,judge)
    if verdict != "investigate":
        reasons.append(verdict)
        review["priority"] = "hold"
        review["reason"] = "rule and model disagree"
    review["hold_reasons"] = reasons
    return dict(candidate,status="research_only",source=source,commercial=review,
                passages=assessment["examined"])


def run(judge, fetcher, excluded, budget, visits, previous=None):
    completed, visited, pending = set(), set(), []
    if previous is not None:
        completed.update(previous["completed_queries"])
        visited.update(previous["visited_domains"])
        for item in previous["unchecked"]:
            # Treat checkpoints as untrusted. Reapply URL and exclusion checks before any visit.
            if not eligible({"url":item["url"], "excerpt":""}, excluded | visited):
                continue
            if canonical_domain(item["url"]) != item["domain"]:
                raise ValueError("checkpoint domain does not match source")
            pending.append(item)
    remaining = [q for q in PHRASES if q not in completed]
    rows, queries = search(phrases=remaining) if remaining else ([], [])
    completed.update(q["query"] for q in queries if "error" not in q)
    blocked = excluded | visited | {c["domain"] for c in pending}
    backlog = previous.get("unscreened", []) if previous else []
    deferred = []
    fresh, counts = shortlist(backlog + rows,judge,blocked,budget,deferred)
    candidates = pending + fresh
    results = [verify(c,fetcher,judge) for c in candidates[:visits]]
    results.sort(key=lambda r:r.get("commercial",{}).get("priority")!="inspect_first")
    summary = dict(indexed=len(rows), carried_rows=len(backlog), remaining_rows=len(deferred),
                   screening=counts, shortlisted=len(candidates),
                   visited=len(results), outcomes=dict(Counter(r["status"] for r in results)),
                   priorities=dict(Counter(r["commercial"]["priority"] for r in results if "commercial" in r)),
                   incomplete=any("error" in q for q in queries))
    summary["diagnostics"] = metrics(backlog + rows, candidates, results, exclusion, blocked)
    visited.update(r["domain"] for r in results)
    return dict(summary=summary, queries=queries, results=results, unchecked=candidates[visits:],
                unscreened=deferred,
                completed_queries=sorted(completed), visited_domains=sorted(visited))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    engines = parser.add_mutually_exclusive_group(required=True)
    engines.add_argument("--gguf",type=Path)
    engines.add_argument("--model-dir",type=Path)
    parser.add_argument("--exclude",type=Path)
    parser.add_argument("--continue-from",type=Path)
    parser.add_argument("--screen",type=int,default=20)
    parser.add_argument("--visit",type=int,default=5)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if not 1<=args.visit<=args.screen<=100 or args.out.exists():
        parser.error("require 1 <= visit <= screen <= 100 and a new output path")
    os.umask(0o077)
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(x.strip()) for x in args.exclude.read_text().splitlines() if x.strip()}
        if None in excluded:
            parser.error("invalid exclusion domain")
    if args.gguf:
        from .compact_judge import CompactJudge
        judge = CompactJudge(args.gguf)
    else:
        from .semantic_review import LocalJudge
        judge = LocalJudge(args.model_dir)
    if not os.environ.get("SSL_CERT_FILE") and not os.environ.get("SSL_CERT_DIR"):
        try:
            import certifi
        except ImportError:
            pass
        else:
            os.environ["SSL_CERT_FILE"] = certifi.where()
    previous = json.loads(args.continue_from.read_text(encoding="utf-8")) if args.continue_from else None
    report = run(judge,ObservedFetcher(timeout=10),excluded,args.screen,args.visit,previous)
    report["engine"] = "gguf" if args.gguf else "transformers"
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as out:
        json.dump(report,out,indent=2)
    print("commercial",json.dumps(report["summary"]))
    if report["summary"]["incomplete"]:
        raise SystemExit("Incomplete search. Partial results saved.")


if __name__ == "__main__":
    main()
