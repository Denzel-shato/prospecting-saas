"""Prioritise indexed statements, then recheck the exact pages before deeper research."""
import argparse
import csv
import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from .canon import canonical_domain, is_first_party_candidate
from .buyer_access import access
from .context import NON_SELF_KINDS, page_kind
from .evidence import PageSnapshot
from .fetch import PoliteFetcher
from .htmlparse import parse_html
from .operations import _RESEARCH_HINTS, research_hints

IMPACT = re.compile(r"\b(?:availability|in[- ]stock|out of stock|backorders?|refunds?|"
                    r"delays?|missed calls?|overloaded|backlog|cannot guarantee)\b", re.I)
STALE = re.compile(r"\b(?:fixed(?![\s-]+(?:price|pricing|rate|fee|cost|date|time|schedule|term|duration)s?\b)|resolved|no longer|were not able|previously|used to|formerly)\b", re.I)


TEMPORARY = re.compile(r"\b(?:temporary|temporarily|relocation|until further notice|holiday closure|storm damage)\b", re.I)


def screen(rows, excluded=()):
    rows = list(rows)
    aliases = {}
    for row in rows:
        key = (row.get("company_id") or "").strip().casefold()
        domain = canonical_domain(row["url"].strip())
        if key and domain:
            if key != aliases.setdefault(domain, key):
                raise ValueError("conflicting company IDs for one domain")
    excluded_ids = {aliases[d] for d in excluded if d in aliases}
    best, counts = {}, Counter()
    for row in rows:
        counts["rows"] += 1
        url, excerpt = row["url"].strip(), row["excerpt"].strip()
        domain = canonical_domain(url)
        if not is_first_party_candidate(domain) or domain in excluded or aliases.get(domain) in excluded_ids:
            counts["excluded"] += 1
            continue
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.username is not None or parts.query or parts.fragment
                or (page_kind(url) in NON_SELF_KINDS and parts.path.rstrip("/") not in
                    ("/customer-service", "/pages/customer-service"))):
            counts["unsupported_page"] += 1
            continue
        match = next((key for key, pattern in _RESEARCH_HINTS.items() if pattern.search(excerpt)), None)
        if not match or match == "manual_approval" or STALE.search(excerpt):
            counts["insufficient_or_historical"] += 1
            continue
        temporary = bool(TEMPORARY.search(excerpt) or TEMPORARY.search(parts.path))
        rank = 0 if temporary else 2 if IMPACT.search(excerpt) else 1
        group = ("company", aliases[domain]) if domain in aliases else ("domain", domain)
        if group in best:
            counts["duplicate_company"] += 1
            if best[group]["rank"] >= rank:
                continue
        best[group] = dict(archive_timestamp=row.get("archive_timestamp"), query=row.get("query"),
                           domain=domain, url=url, category=match, rank=rank, temporary_warning=temporary,
                            status="unverified_search_result")
    return sorted(best.values(), key=lambda x: (-x["rank"], x["domain"])), dict(counts)


def page(fetcher, url, domain):
    result = fetcher.fetch(url)
    final = result.final_url or url
    if not result.ok or canonical_domain(final) != domain or not final.startswith("https://"):
        return None
    return PageSnapshot(final, result.fetched_at, parse_html(result.text or "", final),
                        urlsplit(final).path in ("", "/"))


def investigate(candidate, fetcher):
    domain = candidate["domain"]
    source = page(fetcher, candidate["url"], domain)
    if not source:
        return dict(candidate, status="source_unavailable")
    hint = next((h for h in research_hints(domain, [source])
                 if h["category"] == candidate["category"]), None)
    if not hint or STALE.search(hint["excerpt"]):
        return dict(candidate, status="claim_not_confirmed")
    pages = [source]
    root = "https://" + urlsplit(source.url).netloc + "/"
    if not source.is_homepage:
        home = page(fetcher, root, domain)
        if home:
            pages.append(home)
    links = pages[-1].page.links
    for href, _ in links:
        if (href.startswith("https://") and canonical_domain(href) == domain
                and urlsplit(href).path.rstrip("/") in ("/contact", "/contact-us")
                and not urlsplit(href).query and href != source.url):
            contact = page(fetcher, href, domain)
            if contact:
                pages.append(contact)
            break
    for href, _ in links:
        if (href.startswith("https://") and canonical_domain(href) == domain
                and urlsplit(href).path.rstrip("/") in ("/team", "/about", "/about-us", "/leadership", "/staff", "/our-team", "/our-staff")
                and not urlsplit(href).query and href != source.url):
            team = page(fetcher, href, domain)
            if team:
                pages.append(team)
            break
    leaders, route = access(pages, domain, None)
    return dict(candidate, status="human_review", leaders=leaders, evidence=hint, published_route=route,
                scope_verified=False, budget="unknown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("csv", type=Path, nargs="?")
    source.add_argument("--search", action="store_true", help="Search archived pages for operational issues")
    parser.add_argument("--exclude", type=Path)
    parser.add_argument("--verify", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.verify <= 40:
        parser.error("verify must be 0 to 40")
    os.umask(0o077)
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(line.strip()) for line in args.exclude.read_text().splitlines() if line.strip()}
        if None in excluded:
            parser.error("invalid exclusion domain")
    if args.out.exists():
        parser.error("choose a new output filename")
    queries = []
    if args.search:
        from .problem_search import search
        rows, queries = search()
        candidates, counts = screen(rows, excluded)
    else:
        with args.csv.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.DictReader(stream)
            if not {"url", "excerpt"} <= set(rows.fieldnames or []):
                parser.error("expected url,excerpt columns")
            candidates, counts = screen(rows, excluded)
    if args.verify:
        fetcher = PoliteFetcher()
        for i, candidate in enumerate(candidates[:args.verify]):
            candidates[i] = investigate(candidate, fetcher)
    statuses = dict(Counter(c["status"] for c in candidates))
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(dict(queries=queries, counts=counts, statuses=statuses, candidates=candidates), output, indent=2)
    print(counts, statuses)
    if queries and "error" in queries[-1]:
        raise SystemExit("Search incomplete: " + queries[-1]["error"])


if __name__ == "__main__":
    main()
