"""Bounded discovery and unsent operations outreach. No delivery credentials required."""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

from .approval import SuppressionLedger, assess_recipient, normalize_email
from .canon import canonical_domain, is_first_party_candidate
from .discovery import build_adapters
from .evidence import ASSERTABLE_LEVELS, make_id
from .fetch import PoliteFetcher
from .pipeline import RunConfig, run_pipeline
from .policy import load_policy
from .pilot_metrics import scope_check, summarise
from .prioritisation import prioritise_company

ROOT = Path(__file__).resolve().parents[1]
CTA = ("Would you be open to a brief introductory conversation to discuss your current "
       "challenges and explore how I could support your business?")
ANGLES = {
    "manual_data_handling": (
        "Cutting repeat data entry",
        "If that work still takes up staff time, I could build a workflow that captures each "
        "request once, checks for missing details and flags exceptions for a person to review. "
        "That could cut down on corrections as volume grows."),
    "integration_gap": (
        "Keeping records in sync",
        "When teams have to check two systems for the latest update, a change in one can easily "
        "be missed in the other. I could connect the tools you use and give staff a short list "
        "of records that need attention when a sync fails."),
    "operational_delay_or_backlog": (
        "Spotting overdue requests earlier",
        "If this is still affecting turnaround times, I could build a shared work queue that "
        "shows who owns each request and flags overdue work before a customer has to chase it. "
        "That would give your team a way to prioritise the requests most at risk.")
}
ROUTES = ("operations", "business", "office", "hello", "contact", "team", "enquiries",
          "inquiries", "enquiry", "info", "partnerships", "sales")
UNSAFE = re.compile(r"[@{}<>]|https?://|www\.|[\x00-\x1f]|\b(?:resolved|fixed|no longer|used to|"
                    r"previously|once had|stopped|never|not manually|do not have|don't have|"
                    r"historically|in the past|until recently|back in 20[0-9]{2}|had a backlog|"
                    r"no backlog|no delays|without delays|last year|formerly)\b", re.I)


def campaign_policy():
    raw = json.loads((ROOT / "icp/ai-automation-service-businesses.json").read_text())
    raw.update(id="denzel-operations-us-v1", name="Operations consulting for US service businesses",
               seller="Denzel Shato, software and automation consultant",
               notes="Experimental triage. A human must validate scope, evidence and contact.",
               drafts={"enabled": True})
    raw["policy_version"] = "1.1.0"
    raw["page_selection"].update(
        extra_segments={"service_hub": ["booking", "book", "appointments", "faq", "faqs",
                                       "request-service", "request-an-estimate"],
                        "contact": ["customer-service"]},
        slot_order=["contact", "about", "service", "service", "team", "work", "service_other", "detail"])
    return load_policy(raw)


def first_party(url, domain):
    return url.startswith(("https://", "http://")) and canonical_domain(url) == domain


def proof(company, domain):
    score = company["score"]
    allowed = (set(company["verified_evidence_ids"]) & set(score["problem_fit"]["evidence_ids"])
               & set(score["opportunity"]["evidence_ids"]))
    for ev in company["evidence"]:
        category, quote = ev["value"], ev["excerpt"]
        if (ev["id"] in allowed and ev["claim_type"] == "signal:operational_friction"
                and ev["company_key"] == company["domain"] and ev["level"] in ASSERTABLE_LEVELS
                and ev["source_type"] == "first_party_page" and first_party(ev["source_url"], domain)
                and category in ANGLES and 12 <= len(quote) <= 200 and not UNSAFE.search(quote)
                and ev["id"] == make_id(ev["company_key"], ev["claim_type"], category,
                                        ev["source_url"], quote)):
            yield ev


def route_for(company, domain):
    routes = []
    for route in company["contact_intelligence"]["public_business_inboxes"]:
        try:
            address = normalize_email(route["email"])
        except ValueError:
            continue
        local, host = address.split("@")
        if (local in ROUTES and canonical_domain(host) == domain
                and route.get("published_on_first_party_site") is True
                and route.get("status") == "published_unverified"
                and first_party(route["source_url"], domain)):
            routes.append((ROUTES.index(local), address, route))
    return min(routes, key=lambda r: r[:2])[2] if routes else None


def shortlist(companies, limit, excluded=(), suppressed=()):
    selected, held, seen = [], [], set()
    ranked = sorted(((prioritise_company(c)["score"], c) for c in companies),
                    key=lambda pair: (-pair[0], pair[1]["domain"]))
    for priority, company in ranked:
        domain = canonical_domain(company["domain"])
        score = company["score"]
        if not is_first_party_candidate(domain) or domain in seen or domain in excluded:
            reason = "excluded_or_duplicate_domain"
        elif (score["disposition"] != "qualified" or score["company_type"] != "service_business"
              or score["hard_exclusions"] or company["tier"] not in ("strong", "possible")):
            reason = "company_fit"
        elif not (signals := list(proof(company, domain))):
            reason = "no_current_verified_problem"
        elif priority < 70 and not (priority >= 50 and len({s["value"] for s in signals}) >= 2):
            reason = "insufficient_priority"
        elif not (route := route_for(company, domain)):
            reason = "no_published_business_route"
        elif route["email"] in suppressed:
            reason = "suppressed"
        elif len(selected) >= limit:
            reason = "review_limit"
        else:
            seen.add(domain)
            selected.append(make_review(company, domain, priority, signals, route))
            continue
        held.append({"domain": company["domain"], "reason": reason,
                     "research_hints": company.get("research_hints", [])})
    return {"reviews": selected, "held": held, "counts": dict(Counter(h["reason"] for h in held))}


def make_review(company, domain, priority, signals, route):
    scope = scope_check(signals)
    signal = max(signals, key=lambda e: e["id"] in scope["consequence_evidence_ids"])
    topic, proposal = ANGLES[signal["value"]]
    if {s["value"] for s in signals} >= {"manual_data_handling", "integration_gap"}:
        topic = "Keeping updates consistent across your tools"
        proposal = ("If the manual work is tied to the gap between your systems, I could connect "
                    "them so staff enter an update once and only need to check exceptions. "
                    "That could reduce the risk of someone acting on an outdated record.")
    body = (f'Hello,\n\nI noticed this on {domain} — “{signal["excerpt"]}”\n\n'
            f"{proposal}\n\n{CTA}\n\nDenzel Shato\nSoftware & Automation Consultant\n"
            "denzelshato.com\n\nIf you'd prefer no further emails, reply unsubscribe.")
    item = {"prospect": {"domain": domain, "contact_intelligence": {"public_business_inboxes": [route]}},
            "labels": {k: "" for k in ("email_verified", "verified_email", "email_verification_source",
                                        "contact_route_confirmed", "jurisdiction_cleared", "recipient_type_cleared")},
            "subject": f"{topic} at {domain}", "body": body,
            "sender_identity": "Denzel Shato <denzelshato.business@gmail.com>", "reply_to": "hello@denzelshato.com"}
    return {"status": "UNSENT_DRAFT", "domain": domain, "company": company["name"], "priority": priority,
            "leaders_for_review": company["decision_makers"], "evidence": signals,
            "opportunity": company["score"]["opportunity"], "project_floor_usd": 1500,
            "scope_check": scope, "scope_supports_floor": False, "evidence_confirmed_current": False, "item": item}


def prepare(reviews, campaign, due, suppression):
    from datetime import datetime
    if not campaign.strip() or datetime.fromisoformat(due.replace("Z", "+00:00")).tzinfo is None:
        raise ValueError("supply a campaign and timezone-aware due date")
    if not reviews or not suppression.path.is_file():
        raise ValueError("select reviews and provide the existing suppression ledger")
    items, seen = [], set()
    for review in reviews:
        if review["scope_supports_floor"] is not True or review["evidence_confirmed_current"] is not True:
            raise ValueError("confirm current evidence and project scope before preparing")
        item = review["item"]
        if (not item["prospect"]["contact_intelligence"]["public_business_inboxes"]
                or item["prospect"]["domain"] != review["domain"]
                or route_for(item["prospect"], review["domain"]) !=
                item["prospect"]["contact_intelligence"]["public_business_inboxes"][0]):
            raise ValueError("published business route must match the reviewed company")
        check = assess_recipient(item["prospect"], item["labels"], suppression)
        if not check.eligible or check.email in seen:
            raise ValueError("blocked or duplicate recipient: " + ", ".join(check.blockers))
        seen.add(check.email)
        items.append(item)
    return {"campaign_id": campaign, "due_at": due, "mode": "individual" if len(items) == 1 else "batch",
            "items": items}


def write_json(path, data):
    with path.open("x", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2, ensure_ascii=False)
        fp.write("\n")


def discover(args):
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(d.strip()) for d in args.exclude.read_text().splitlines() if d.strip()}
        if None in excluded:
            raise ValueError("expected one company domain per line")
    suppression = SuppressionLedger(args.suppression)
    suppressed = {entry["email"] for entry in suppression.entries()}
    sources = ["manual_csv"] if args.csv else ["wikidata_companies"]
    adapters = build_adapters(sources, manual_csv=args.csv)
    policy = campaign_policy()
    # Disable the legacy studio pitch. This campaign has its own evidence-based copy.
    cfg = RunConfig(policy, ROOT / "runs", max_candidates=args.research, max_research=args.research,
                    draft_count=0, excluded_domains=frozenset(excluded))
    # Use the virtual environment's trust bundle on Macs lacking system Python roots.
    if not os.environ.get("SSL_CERT_FILE") and not os.environ.get("SSL_CERT_DIR"):
        try:
            import certifi
        except ImportError:
            pass
        else:
            os.environ["SSL_CERT_FILE"] = certifi.where()
    result = run_pipeline(cfg, adapters, PoliteFetcher())
    path = Path(result["run_dir"]) / "outreach"
    path.mkdir(mode=0o700)
    report = shortlist(result["companies"], args.limit, excluded, suppressed)
    index = []
    for number, review in enumerate(report.pop("reviews"), 1):
        filename = f"{number:03}.json"
        write_json(path / filename, review)
        index.append({"file": filename, "domain": review["domain"], "priority": review["priority"],
                      "scope_basis": review["scope_check"]["basis"]})
    report.update(shortlist=index, suppression_checked=suppression.path.is_file(),
                  excluded_domains=sorted(excluded), discovery=result["manifest"]["discovery_status"],
                  researched=len(result["companies"]), policy=policy.raw)
    write_json(path / "index.json", report)
    metrics = summarise(result["manifest"], result["companies"], report)
    write_json(path / "metrics.json", metrics)
    print("Pilot status", metrics["state"])
    print(f"{len(index)} unsent reviews from {report['researched']} researched. See {path}/index.json")
    print("Held by reason", report["counts"])
    for adapter in report["discovery"]:
        if adapter["status"] == "blocked":
            raise SystemExit(f"Discovery blocked for {adapter['adapter']}: {adapter['reason']}")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("discover")
    find.add_argument("--suppression", type=Path, default=ROOT / "vm1-data/suppression.jsonl")
    find.add_argument("--csv", help="use a name,url CSV instead of Wikidata")
    find.add_argument("--exclude", type=Path, help="prior campaign domains, one per line")
    find.add_argument("--research", type=int, default=40)
    find.add_argument("--limit", type=int, default=10)
    stage = commands.add_parser("prepare")
    stage.add_argument("reviews", type=Path, nargs="+")
    stage.add_argument("--campaign", required=True)
    stage.add_argument("--due", required=True)
    stage.add_argument("--suppression", type=Path, default=ROOT / "vm1-data/suppression.jsonl")
    stage.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "discover":
        if not 1 <= args.limit <= 100 or not 1 <= args.research <= 500:
            parser.error("limit must be 1–100 and research target 1–500")
        discover(args)
    else:
        reviews = [json.loads(p.read_text(encoding="utf-8")) for p in args.reviews]
        draft = prepare(reviews, args.campaign, args.due, SuppressionLedger(args.suppression))
        write_json(args.out, draft)
        print("Unapproved draft written to", args.out)


if __name__ == "__main__":
    main()
