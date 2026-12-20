"""Aggregate diagnostic counts. Only fixed labels and counts belong in public logs."""
import argparse
import json

from .commercial_scan import (PHRASES, commercial_review, exclusion, shortlist, verify)
from .compact_judge import CompactJudge
from .scan_metrics import ObservedFetcher, report
from .problem_search import search
from .research_eval import CASES, baseline
from .semantic_review import decide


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
            print("first8",json.dumps(report(rows, candidates, results, exclusion, set())),flush=True)
    print("expanded",json.dumps(report(rows, candidates, results, exclusion, set())),flush=True)
    print("controls",json.dumps(controls(judge)),flush=True)


if __name__ == "__main__":
    main()
