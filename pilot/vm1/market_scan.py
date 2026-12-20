"""Bounded multi-market research. No approval, draft generation or delivery."""
import argparse
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from .canon import canonical_domain, is_first_party_candidate
from .buyer_access import access
from .discovery import ApiClient, DiscoveryBlocked, WikidataAdapter
from .evidence import verify_evidence
from .fetch import PoliteFetcher
from .guard import require_zero_cost, FREE_KEYLESS
from .operations import extract_operational_friction, research_hints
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


def inspect_site(row, fetcher, judge=None):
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

    visit(("faq","faqs","frequently-asked-questions","customer-service","ordering","shipping","shipping-returns","shipping-and-returns","reservations"))
    visit(("how-to-buy","shop","events","private-events","bookings","wholesale","delivery","shipping-returns","tours"))
    evidence = [h for h in research_hints(domain,pages)
                if h["category"] != "manual_approval" and not STALE.search(h["excerpt"])]
    by_url = {p.url:p.page for p in pages}
    for ev in extract_operational_friction(domain,pages):
        if verify_evidence(ev,by_url) and not STALE.search(ev.excerpt):
            evidence.append(dict(category=ev.value, excerpt=ev.excerpt, source_url=ev.source_url,
                                 fetched_at=ev.fetched_at))
    if judge is not None:
        from .semantic_review import assess_pages
        assessment = assess_pages(domain, pages, judge)
        row = dict(row, semantic=assessment, rule_match=bool(evidence))
    if not evidence:
        return dict(row,status="no_confirmed_signal")
    visit(("team","our-team","meet-the-team","leadership","about-us","about","our-story","staff","our-staff"))
    visit(("contact","contact-us","get-in-touch"))
    leaders, route = access(pages, domain, row["name"])
    return dict(row,status="review",evidence=evidence,leaders=leaders,role_inbox=route,
                direct=any(p["published_email"] for p in leaders),commercial_fit="unverified")


def metrics(results):
    reviews = [r for r in results if r["status"]=="review"]
    return dict(researched=len(results), reachable=sum(r["status"]!="unreachable" for r in results),
                reviews=len(reviews), named=sum(bool(r["leaders"]) for r in reviews),
                direct=sum(r["direct"] for r in reviews), role=sum(bool(r["role_inbox"]) for r in reviews))


def benchmark(results, manual=None):
    stats = {"total":metrics(results)}
    for key in ("source","sector","market"):
        stats[key] = {v:metrics([r for r in results if r[key]==v]) for v in sorted({r[key] for r in results})}
    assessed = [row for row in results if "semantic" in row]
    if assessed:
        stats["shadow"] = {
            "sites":len(assessed),
            "passages":sum(r["semantic"]["examined"] for r in assessed),
            "model_only":sum(bool(r["semantic"]["findings"]) and not r["rule_match"] for r in assessed),
            "rules_only":sum(r["rule_match"] and not r["semantic"]["findings"] for r in assessed),
            "both":sum(r["rule_match"] and bool(r["semantic"]["findings"]) for r in assessed),
        }
    if manual is not None:
        for key in ("contacted", "replies", "researched", "reviews"):
            if manual.get(key) is not None and (type(manual[key]) is not int or manual[key] < 0):
                raise ValueError("invalid manual count")
        for numerator, denominator in (("replies","contacted"), ("reviews","researched")):
            if manual.get(numerator) is not None and manual.get(denominator) is not None:
                if manual[numerator] > manual[denominator]:
                    raise ValueError("inconsistent manual counts")
        stats["manual"] = {k:manual.get(k) for k in ("contacted","replies","researched","reviews")}
        stats["manual_reply_rate"] = (manual["replies"]/manual["contacted"]
                                      if manual.get("contacted") and manual.get("replies") is not None else None)
        stats["review_rate_difference"] = (
            stats["total"]["reviews"]/len(results) - manual["reviews"]/manual["researched"]
            if results and manual.get("researched") and manual.get("reviews") is not None else None)
    return stats


def scan(limit, offset, excluded, judge=None):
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
    results = [inspect_site(row,fetcher,judge) for row in candidates[:limit]]
    results.sort(key=lambda r:(r["status"]!="review",not r.get("direct"),not r.get("role_inbox")))
    return dict(sources=sources,pool=len(candidates),benchmark=benchmark(results),results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--exclude", type=Path)
    parser.add_argument("--shadow-model", type=Path, help="Compare local model without changing shortlist")
    parser.add_argument("--manual", type=Path)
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
    manual = json.loads(args.manual.read_text()) if args.manual else None
    benchmark([], manual)
    if not os.environ.get("SSL_CERT_FILE") and not os.environ.get("SSL_CERT_DIR"):
        try:
            import certifi
        except ImportError:
            pass
        else:
            os.environ["SSL_CERT_FILE"] = certifi.where()
    judge = None
    if args.shadow_model:
        from .semantic_review import LocalJudge
        judge = LocalJudge(args.shadow_model)
    report = scan(args.limit,args.offset,excluded,judge)
    report["benchmark"] = benchmark(report["results"], manual)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as output:
        json.dump(report,output,indent=2)
    print(json.dumps(report["benchmark"]))
    print("pool",report["pool"],"source counts",{k:v.get("found","blocked") for k,v in report["sources"].items()})
    if not report["pool"]:
        raise SystemExit("No eligible sites. Check source diagnostics.")


if __name__=="__main__":
    main()
