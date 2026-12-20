"""Bounded multi-market research. No approval, draft generation or delivery."""
import argparse
import json
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from .canon import canonical_domain, is_first_party_candidate
from .contacts import _EMAIL, _BAD_CONTEXT, extract_public_contacts
from .context import block_is_third_party, page_kind, NON_SELF_KINDS
from .discovery import ApiClient, DiscoveryBlocked, WikidataAdapter
from .evidence import verify_evidence, verify_excerpt_parts
from .fetch import PoliteFetcher
from .guard import require_zero_cost, FREE_KEYLESS
from .operations import extract_operational_friction, research_hints
from .outreach import route_for
from .people import find_decision_makers
from .problem_first import page, STALE

MARKETS = {"United States": "Q30", "United Kingdom": "Q145", "Canada": "Q16", "Australia": "Q408"}
SECTORS = {"winery": "Q156362", "bookshop": "Q200764"}


class BreweryClient(ApiClient):
    ALLOWED_HOSTS = frozenset({"api.openbrewerydb.org"})


def breweries(client, country, offset):
    require_zero_cost("openbrewerydb", FREE_KEYLESS)
    params = urlencode(dict(by_country=country, per_page=50, page=offset + 1))
    data = client.request_json("GET", "https://api.openbrewerydb.org/v1/breweries?" + params)
    if not isinstance(data, list):
        raise DiscoveryBlocked("unexpected brewery response")
    return [dict(name=r["name"], url=r["website_url"], market=country, sector="brewery",
                 source="Open Brewery DB", source_id=r.get("id")) for r in data if
            isinstance(r, dict) and r.get("country")==country and r.get("website_url")
            and r.get("name") and r.get("brewery_type") not in {"closed","planning","large"}]


def directory(client, sector, offset):
    countries = " ".join("wd:"+v for v in MARKETS.values())
    query = f"""SELECT ?item ?website ?country ?name WHERE {{
      VALUES ?country {{ {countries} }}
      wd:{SECTORS[sector]} rdfs:label ?kind .
      FILTER(LANG(?kind)="en" && LCASE(STR(?kind)) IN ("{sector}", "{'book vendor' if sector=='bookshop' else sector}"))
      ?item wdt:P31 wd:{SECTORS[sector]} ; wdt:P17 ?country ; wdt:P856 ?website ; rdfs:label ?name .
      FILTER(LANG(?name)="en")
      FILTER NOT EXISTS {{ ?item wdt:P576 ?end }}
      FILTER NOT EXISTS {{ ?item wdt:P414 ?exchange }}
    }} ORDER BY ?item ?website LIMIT 200 OFFSET {offset * 200}"""
    data = WikidataAdapter(client)._get(query)
    markets = {v:k for k,v in MARKETS.items()}
    results = []
    try:
        for row in data["results"]["bindings"]:
            country = markets[row["country"]["value"].split("/")[-1]]
            results.append(dict(name=row["name"]["value"], url=row["website"]["value"],
                                market=country, sector=sector, source="Wikidata",
                                source_id=row["item"]["value"]))
    except (TypeError, KeyError) as exc:
        raise DiscoveryBlocked("unexpected directory response") from exc
    return results


def balanced(rows, excluded):
    groups = defaultdict(deque)
    seen = set(excluded)
    for row in rows:
        domain = canonical_domain(row["url"])
        if domain in seen or not is_first_party_candidate(domain):
            continue
        url = urlsplit(row["url"])
        if url.scheme not in ("http","https") or url.username is not None:
            continue
        seen.add(domain)
        groups[row["sector"],row["market"]].append(dict(row, domain=domain, url="https://"+url.hostname+"/"))
    # Alternate sectors first, then countries within each sector.
    keys = [(s,m) for m in MARKETS for s in (*SECTORS,"brewery") if (s,m) in groups]
    while keys:
        for key in keys:
            yield groups[key].popleft()
        keys = [k for k in keys if groups[k]]


def access(pages, domain, name):
    leaders = []
    for person in find_decision_makers(pages, company_key=domain, company_name=name):
        snap = next(p for p in pages if p.url == person.source_url)
        if not verify_excerpt_parts(person.excerpt_parts, snap.page):
            continue
        entry = dict(name=person.name, title=person.title, source=snap.url, published_email=None)
        leaders.append(entry)
        if page_kind(snap.url, snap.is_homepage) in NON_SELF_KINDS:
            continue
        for i, block in enumerate(snap.page.blocks):
            if (len(block)>200 or person.name not in block or person.title not in block
                    or snap.page.ctx_at(i) & _BAD_CONTEXT or block_is_third_party(snap.page,i)):
                continue
            emails = _EMAIL.findall(block)
            if len(emails)!=1:
                continue
            local, host = emails[0].lower().split("@")
            names = person.name.lower().split()
            if (canonical_domain(host)==domain and len(names)>=2 and
                    re.sub(r"[._-]", "", local) == names[0]+names[-1]):
                entry["published_email"] = emails[0].lower()
                entry["verification"] = "published_unverified"
    route = route_for({"contact_intelligence": extract_public_contacts(domain,pages)}, domain)
    return leaders, route


def inspect_site(row, fetcher):
    domain = row["domain"]
    home = page(fetcher,row["url"],domain)
    if not home:
        return dict(row,status="unreachable")
    pages = [home]
    paths = {}
    for href, _ in home.page.links:
        link = urlsplit(href)
        if (link.scheme=="https" and not link.query and not link.fragment and not link.username
                and canonical_domain(href)==domain):
            paths[link.path.lower().strip("/").removeprefix("pages/")] = href

    def visit(slugs):
        for slug in slugs:
            if slug in paths:
                snap = page(fetcher, paths[slug], domain)
                if snap:
                    pages.append(snap)
                break

    visit(("faq","faqs","frequently-asked-questions","customer-service","ordering","shipping","reservations"))
    visit(("events","private-events","bookings","wholesale","delivery","shipping-returns","tours"))
    evidence = [h for h in research_hints(domain,pages)
                if h["category"] != "manual_approval" and not STALE.search(h["excerpt"])]
    by_url = {p.url:p.page for p in pages}
    for ev in extract_operational_friction(domain,pages):
        if verify_evidence(ev,by_url) and not STALE.search(ev.excerpt):
            evidence.append(dict(category=ev.value, excerpt=ev.excerpt, source_url=ev.source_url,
                                 fetched_at=ev.fetched_at))
    if not evidence:
        return dict(row,status="no_confirmed_signal")
    visit(("team","our-team","meet-the-team","leadership","about-us","about","our-story"))
    visit(("contact","contact-us","get-in-touch"))
    leaders, route = access(pages, domain, row["name"])
    return dict(row,status="review",evidence=evidence,leaders=leaders,role_inbox=route,
                direct=any(p["published_email"] for p in leaders),commercial_fit="unverified")


def metrics(results):
    reviews = [r for r in results if r["status"]=="review"]
    return dict(researched=len(results), reachable=sum(r["status"]!="unreachable" for r in results),
                reviews=len(reviews), named=sum(bool(r["leaders"]) for r in reviews),
                direct=sum(r["direct"] for r in reviews), role=sum(bool(r["role_inbox"]) for r in reviews))


def benchmark(results):
    stats = {"total":metrics(results)}
    for key in ("source","sector","market"):
        stats[key] = {v:metrics([r for r in results if r[key]==v]) for v in sorted({r[key] for r in results})}
    stats["manual_reported"] = {"contacted":100,"replies_at_checkpoint":1,
                                "researched":None,"comparable_yield":None}
    return stats


def scan(limit, offset, excluded):
    rows, sources = [], {}
    for client, method, groups in [(ApiClient(timeout=35),directory,SECTORS),
                                   (BreweryClient(timeout=20),breweries,MARKETS)]:
        for group in groups:
            try:
                found = method(client,group,offset)
            except DiscoveryBlocked as exc:
                sources[group] = dict(error=str(exc))
                break
            sources[group] = dict(found=len(found))
            rows.extend(found)
            time.sleep(2)
    fetcher = PoliteFetcher(timeout=8)
    candidates = list(balanced(rows,excluded))
    results = [inspect_site(row,fetcher) for row in candidates[:limit]]
    results.sort(key=lambda r:(r["status"]!="review",not r.get("direct"),not r.get("role_inbox")))
    return dict(sources=sources,pool=len(candidates),benchmark=benchmark(results),results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--exclude", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 1<=args.limit<=100 or not 0<=args.offset<=100 or args.out.exists():
        parser.error("use limit 1–100, offset 0–100 and a new output path")
    os.umask(0o077)
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(d.strip()) for d in args.exclude.read_text().splitlines() if d.strip()}
        if None in excluded:
            parser.error("invalid prior domain")
    report = scan(args.limit,args.offset,excluded)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as output:
        json.dump(report,output,indent=2)
    print(json.dumps(report["benchmark"]))
    print("pool",report["pool"],"source counts",{k:v.get("found","blocked") for k,v in report["sources"].items()})
    if not report["pool"]:
        raise SystemExit("No eligible sites. Check source diagnostics.")


if __name__=="__main__":
    main()
