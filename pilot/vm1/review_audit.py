"""Blind site-level review and measurement for private market scan files."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from .research_eval import evaluate


def samples(scan):
    result = {}
    for row in scan["results"]:
        if "semantic" not in row:
            continue
        key = row["domain"]
        if key in result:
            raise ValueError("duplicate domain")
        result[key] = row
    if not result:
        raise ValueError("no reachable sites with shadow analysis")
    return result


def worksheet(scan):
    entries = []
    for domain, row in sorted(samples(scan).items()):
        urls = {row["url"], *row["semantic"].get("source_pages", [])}
        entries.append(dict(domain=domain, pages=sorted(urls), investigate=None,
                            current_problem=None, evidence_url="", rationale="",
                            scope_supports_floor=None, scope_basis=""))
    digest = hashlib.sha256(json.dumps(scan, sort_keys=True).encode()).hexdigest()
    return {"scan_id": digest, "sites": entries}


def compare(scan, labels):
    expected = worksheet(scan)
    rows = samples(scan)
    if (labels["scan_id"] != expected["scan_id"] or len(labels["sites"]) != len(rows)
            or {r["domain"] for r in labels["sites"]} != set(rows)):
        raise ValueError("labels do not match the original scan")
    cases, positive_scope = [], 0
    for item in labels["sites"]:
        key = item["domain"]
        choice = item["investigate"]
        if choice is None:
            continue
        if type(choice) is not bool or not item["rationale"].strip():
            raise ValueError("each judgement requires a boolean and explanation")
        if choice and (item["current_problem"] is not True or
                       item["evidence_url"] not in rows[key]["semantic"]["source_pages"]):
            raise ValueError("positive judgements require a current issue on an inspected page")
        if item["scope_supports_floor"] is True:
            if not choice or not item["scope_basis"].strip():
                raise ValueError("scope assessment needs positive evidence and a commercial basis")
            positive_scope += 1
        cases.append((key, choice, rows[key]))
    rules = lambda r: r["rule_match"]
    model = lambda r: bool(r["semantic"]["findings"])
    return {"eligible":len(rows), "labelled":len(cases), "complete":len(rows)==len(cases),
            "human_scope_candidates":positive_scope,
            "rules":evaluate(cases,rules), "model":evaluate(cases,model),
            "either":evaluate(cases,lambda r: rules(r) or model(r))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan",type=Path)
    parser.add_argument("--labels",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    os.umask(0o077)
    scan = json.loads(args.scan.read_text())
    output = compare(scan,json.loads(args.labels.read_text())) if args.labels else worksheet(scan)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(output,stream,indent=2)


if __name__ == "__main__":
    main()
