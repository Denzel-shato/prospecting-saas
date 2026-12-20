"""Aggregate diagnostic counts. Only fixed labels and counts belong in public logs."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone

from .commercial_scan import (PHRASES, commercial_review, exclusion, shortlist, verify)
from .compact_judge import CompactJudge
from .fetch import PoliteFetcher
from .problem_search import search
from .research_eval import CASES, baseline
from .semantic_review import decide


class ObservedFetcher(PoliteFetcher):
    def fetch(self, url):
        result = super().fetch(url)
        error = result.error or ""
        if error.startswith("robots:"):
            code = "robots_unavailable" if "unreachable" in error else "robots_policy"
        elif error.startswith("http_") and error[5:].isdigit():
            code = error
        elif error.startswith("unsafe_url"):
            code = "dns_or_url"
        elif error.startswith("network:"):
            code = "transport"
        elif "redirect" in error or result.ok:
            code = "redirect_or_scheme"
        else:
            code = "other"
        self.failure_code = code
        return result


def route(c):
    return "both" if c["model_match"] and c["rule_match"] else "model" if c["model_match"] else "rule"


def report(rows, candidates, results):
    audit = Counter()
    for item in rows:
        reason = exclusion(item, set())
        audit["input."+ (reason or "eligible")] += 1
        stamp = str(item.get("archive_timestamp",""))[:4]
        if not reason:
            age = datetime.now(timezone.utc).year-int(stamp) if stamp.isdigit() and stamp.isascii() else -1
            audit["capture."+("unknown" if age<0 else "older_than_two_calendar_years" if age>2 else "recent")] += 1
    for item in candidates:
        audit["selected."+route(item)] += 1
    for item in results:
        audit[route(item)+"."+item["status"]] += 1
        if "failure" in item:
            audit["failure."+item["failure"]] += 1
        if "eligible_passages" in item:
            audit["eligible_passages"] += item["eligible_passages"]
            audit["examined"] += item["passages"]
            audit["zero_eligible_sites"] += int(item["eligible_passages"]==0)
            for label,n in item["passage_counts"].items():
                audit["passage."+label] += n
        if "commercial" in item:
            reasons = item["commercial"]["hold_reasons"]
            audit["decision."+("+".join(reasons) or "inspect_first")] += 1
            audit["evidence."+item["source"]["category"]] += 1
            audit["multiple_candidates"] += int(item["valid_evidence"]>1)
    return dict(audit)


def controls(judge):
    grouped = {"positive":{}, "negative":{}}
    for key, expected, text in CASES:
        gate = decide(text,judge)
        rule = baseline(text)
        review = commercial_review(text,judge)
        grouped["positive" if expected else "negative"][key] = [
            rule, gate, review["model_suggests_consequence"], review["policy_or_capacity_concern"],
            gate=="investigate" and review["priority"]=="inspect_first"]
    return grouped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", required=True)
    args = parser.parse_args()
    judge = CompactJudge(args.gguf)
    rows, queries = search(phrases=PHRASES)
    print("query_counts", [q.get("hits","blocked") for q in queries], flush=True)
    candidates, counts = shortlist(rows,judge,set(),40)
    print("screen",counts,flush=True)
    fetcher = ObservedFetcher(timeout=10)
    results = []
    for candidate in candidates[:20]:
        results.append(verify(candidate,fetcher,judge))
        if len(results)==8:
            print("first8",json.dumps(report(rows,candidates,results)),flush=True)
    print("expanded",json.dumps(report(rows,candidates,results)),flush=True)
    print("controls",json.dumps(controls(judge)),flush=True)


if __name__ == "__main__":
    main()
