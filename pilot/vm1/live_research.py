"""Research only. Source records suggest URLs, never evidence or permission to send."""
import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from urllib.parse import urlsplit

from .buyer_access import access
from .canon import canonical_domain, is_first_party_candidate
from .commercial_scan import ANGLES, PHRASES, commercial_review, exclusion, relevance
from .web_discovery import policy_url, search_web, signal
from .context import UNRELIABLE_CTX, block_is_third_party
from .discovery import ApiClient, DiscoveryBlocked
from .market_scan import BreweryClient, breweries, directory, balanced
from .operations import _RESEARCH_HINTS, research_hints
from .problem_first import page, STALE, TEMPORARY
from .problem_search import search
from .scan_metrics import ObservedFetcher
from .semantic_review import VETO, decide

GAP = re.compile(
    r"\b(?:our|we|the)\b.{0,85}\b(?:not (?:currently |always |automatically )?"
    r"(?:linked|connected|sync(?:ed|hroni[sz]ed)?|integrated|reflect|updated)|"
    r"not (?:a )?[\"“]?real[ -]time|update separately|out of sync|do not share data|cannot keep (?:up|track)|cannot respond to all)\b", re.I)
WORK = re.compile(r"\b(?:inventory|stock|availability|orders?|bookings?|requests?|"
                  r"records?|calendar|systems?|payments?|invoices?|billing|calls?|deliveries|credits?)\b", re.I)
MANUAL = re.compile(r"\b(?:copying|re-?enter(?:ing)?|manually (?:enter|match|reconcile|copy|transfer)|"
                    r"spreadsheets?|entered in (?:two|three|multiple)|paper tickets)\b", re.I)
IMPACT = re.compile(r"\b(?:refunds?|duplicate|reverse|delays?|cancel(?:led|ed)?|"
                    r"missing entries|second delivery|twice|hours?|missed|backorders?)\b", re.I)
SELF = re.compile(r"\b(we|our|us)\b", re.I)
NEGATIVE = re.compile(r"\b(?:we help|teach(?:es|ing)?|training only|tutorial|our clients|our customers experience|formerly|used to|"
                      r"we (?:never|don't|do not) (?:need to |have to )?(?:manually|re-?enter)|"
                      r"now (?:fully )?(?:synced|automated|integrated)|no need to|once had)\b", re.I)
OPS = re.compile(r"(?:^|/)(?:faqs?|frequently-asked-questions|ordering|customer-service|"
                 r"shipping(?:-and-returns)?|reservations|bookings|delivery|availability|wholesale|"
                 r"stock-availability|shipping-information|how-to-order)/?$", re.I)
TEAM = re.compile(r"/(?:about(?:-us)?|meet-the-team|team|leadership|contact(?:-us)?|our-story)/?$", re.I)


def discover(offset=0, completed=()):
    rows, counts = [], {}
    for client, method, group in [(ApiClient(timeout=25), directory, "bookshop"),
                                  (BreweryClient(timeout=20), breweries, "United States")]:
        try:
            found = method(client, group, offset)
            counts[group] = len(found)
            rows.extend(found)
        except DiscoveryBlocked:
            counts[group] = "blocked"
    seeds = list(balanced(rows, set()))
    remaining = [q for q in PHRASES if q not in completed]
    hits, queries = search(phrases=remaining) if remaining else ([], [])
    counts["archive"] = len(hits)
    done = set(completed) | {q["query"] for q in queries if "error" not in q}
    counts["completed_queries"] = len(done)
    counts["done"] = sorted(done)
    seeds.extend(dict(h, source="archive") for h in hits)
    return seeds, counts


def safe(url, domain):
    try:
        parts = urlsplit(url)
        reason = exclusion(dict(url=url, excerpt=""), set())
        return (canonical_domain(url) == domain and is_first_party_candidate(domain)
                and parts.port in (None, 443) and
                (reason is None or (reason == "page_context" and policy_url(url)
                 and parts.path.lower().rstrip("/") in {"/terms","/terms-conditions","/terms-and-conditions",
                     "/terms-of-service","/pages/terms-conditions","/pages/terms-and-conditions",
                     "/policies/terms-of-service","/pages/legal"}))
                and not re.search(r"/(?:account|cart|checkout|login|logout|unsubscribe|admin)(?:/|$)",
                                  parts.path, re.I))
    except ValueError:
        return False


def current_rows(reader):
    for row in reader:
        # A manual hold never becomes permission to fetch from a second provider.
        state = (row.get("review_state") or "").strip().casefold()
        yield dict(url=row["url"], name=row.get("name"), query=row.get("query"),
                   excerpt=row.get("excerpt"), source="current", review_state=state,
                   reviewed_on=row.get("reviewed_on"))


def plans(rows, excluded):
    groups = defaultdict(list)
    rows = list(rows)
    held = {canonical_domain(r.get("url")) for r in rows if r.get("review_state") == "hold"}
    for row in rows:
        url = row.get("url") or ""
        domain = canonical_domain(url)
        if domain in excluded or domain in held or not safe(url, domain):
            continue
        groups[domain].append(row)

    def rank(row):
        excerpt = row.get("excerpt") or ""
        year = str(row.get("archive_timestamp") or "")[:4]
        manual = {"investigate":0,"recheck source":1,"lower priority":3}.get(row.get("review_state"),2)
        return (manual, row["source"] == "archive", -row.get("search_strength", 0), not bool(mechanism(excerpt)), -relevance(excerpt),
                -int(year) if year.isascii() and year.isdigit() else 0, row["url"])

    queues = defaultdict(deque)
    # Rank within a provider before round-robin selection across providers.
    for domain, group in sorted(groups.items(), key=lambda pair: min(rank(r) for r in pair[1])[:-1]):
        ordered = sorted(group, key=rank)
        source = ordered[0]["source"]
        queues[source].append(dict(domain=domain, source=source,
                                   name=ordered[0].get("name") or domain,
                                   urls=list(dict.fromkeys(r["url"] for r in ordered)),
                                   origins=[{k:r[k] for k in ("source","query","archive_timestamp","url","source_id","searched_at","search_strength","review_state","reviewed_on")
                                             if k in r} for r in ordered]))
    active = deque(sorted(queues, key=lambda s: (s != "current", s)))
    while active:
        source = active.popleft()
        yield queues[source].popleft()
        if queues[source]:
            active.append(source)


def collect(plan, fetcher, limit=3):
    domain = plan["domain"]
    first = plan["urls"][0]
    home = "https://" + urlsplit(first).netloc + "/"
    queue = list(dict.fromkeys([first, home, *plan["urls"][1:]]))
    seen, pages, attempts = set(), [], []
    while queue and len(attempts) < limit:
        url = queue.pop(0)
        if url in seen or not safe(url, domain):
            continue
        seen.add(url)
        snap = page(fetcher, url, domain)
        if snap is None:
            reason = getattr(fetcher, "failure_code", "unknown")
            attempts.append(dict(url=url, outcome=reason))
            if reason in {"robots_policy","robots_unavailable","http_429","http_403","dns_or_url"}:
                break
            continue
        if not safe(snap.url, domain) or (snap.url != url and snap.url in seen):
            attempts.append(dict(url=url, outcome="redirect_hold"))
            continue
        seen.add(snap.url)
        pages.append(snap)
        attempts.append(dict(url=url, final=snap.url, fetched_at=snap.fetched_at, outcome="read"))
        links = [link for link, _ in snap.page.links if safe(link, domain)]
        ops = [u for u in links if OPS.search(urlsplit(u).path)]
        team = [u for u in links if TEAM.search(urlsplit(u).path)]
        queue = list(dict.fromkeys(ops + queue + team))
    return pages, attempts


def chunks(text):
    # Retain contiguous verbatim spans. Do not pass addresses to inference.
    for piece in re.split(r"\S*@\S*", text):
        piece = piece.strip()
        while len(piece) > 400:
            end = piece.rfind(". ", 100, 400) + 1 or piece.rfind(" ", 200, 400)
            if end < 1:
                end = 400
            yield piece[:end].strip()
            piece = piece[end:].strip()
        if piece:
            yield piece


def passages(snap):
    p = snap.page
    for i, block in enumerate(p.blocks):
        if p.ctx_at(i) & UNRELIABLE_CTX or block_is_third_party(p, i):
            continue
        if any(rx.search(block) for rx in (VETO, STALE, TEMPORARY, NEGATIVE)):
            continue
        for text in chunks(block):
            if len(text) >= 24 and text in block:
                yield i, text


def context(snap, index, text):
    """Adjacent blocks inform review only. Never combine them into an attributed claim."""
    result = []
    p = snap.page
    for j in (index-1, index+1):
        if not 0 <= j < len(p.blocks) or p.section_at(j) != p.section_at(index):
            continue
        block = p.blocks[j]
        if (not block or len(block)>400 or "@" in block or p.ctx_at(j) & UNRELIABLE_CTX
                or block_is_third_party(p,j)):
            continue
        result.append(dict(block=j, excerpt=block,
                           check_resolution=bool(STALE.search(block) or NEGATIVE.search(block)
                                                 or TEMPORARY.search(block) or VETO.search(block))))
    return result


def mechanism(text):
    if re.search(r"\b(?:if|unless|should)\b.{0,110}\b(?:not reflect|not synced|not linked)\b",text,re.I):
        return None
    if re.search(r"\b(?:sold at our|our (?:store|counter))\b", text,re.I) and re.search(
            r"\b(?:reverse|refund|cancel)\b.{0,30}orders?\b",text,re.I):
        return "possible_disconnect"
    if SELF.search(text) and re.search(r"\b(?:each|every)\b.{0,60}entered in (?:two|three|multiple)",text,re.I):
        return "manual_handoff"
    for kind, pattern in _RESEARCH_HINTS.items():
        if kind != "manual_approval" and pattern.search(text):
            return kind
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if signal(sentence) == "stock" and not re.search(r"\b(?:if|unless|should)\b",sentence,re.I):
            return "possible_disconnect"
        if WORK.search(sentence) and SELF.search(sentence):
            if GAP.search(sentence):
                return "possible_disconnect"
            if MANUAL.search(sentence):
                return "manual_handoff"
    return None


def investigate(plan, fetcher, judge=None, limit=3, model_budget=12):
    pages, attempts = collect(plan, fetcher, limit)
    domain = plan["domain"]
    findings, candidates, seen = [], [], set()
    for snap in pages:
        for index, text in passages(snap):
            if (snap.url,index,text) in seen:
                continue
            seen.add((snap.url,index,text))
            kind = mechanism(text)
            if policy_url(snap.url) and (not kind or signal(text) != "stock"):
                continue
            candidates.append((kind, snap, index, text))
    candidates.sort(key=lambda c: (not c[0], not IMPACT.search(c[3]), -relevance(c[3])))
    calls = 0
    for kind, snap, index, text in candidates:
        verdict = "unassessed"
        if judge and calls < model_budget and not policy_url(snap.url):
            verdict = decide(text, judge)
            calls += 1
        if not kind and verdict != "investigate":
            continue
        finding = dict(policy_only=policy_url(snap.url), category=kind or "model_hypothesis", source_url=snap.url,
                       fetched_at=snap.fetched_at, block=index, excerpt=text, verdict=verdict,
                       impact_terms=bool(IMPACT.search(text)))
        if verdict != "unassessed":
            finding["review"] = commercial_review(text, judge)
        finding["context"] = context(snap, index, text)
        finding["check_resolution"] = any(x["check_resolution"] for x in finding["context"])
        finding["disagreement"] = bool(kind and verdict in ("analyst_hold", "reviewer_hold"))
        findings.append(finding)

    def priority(f):
        return (not f["policy_only"] and not f["check_resolution"] and f["verdict"] == "investigate"
                and f["review"]["priority"] == "inspect_first")

    findings.sort(key=lambda f: (not priority(f), not f["impact_terms"]))
    status = "unreachable" if not pages else "no_live_evidence"
    result = dict(**plan, attempts=attempts, findings=findings, passages=len(seen),
                  assessed=calls, commercial_fit="unverified", budget="unknown")
    if findings:
        status = "research_only"
        best = findings[0]
        review = dict(best.get("review", {}), priority="inspect_first" if priority(best) else "hold",
                      commercial_fit="unverified", budget="unknown")
        _, angle, question, alternative = next(a for a in ANGLES if re.search(a[0],best["excerpt"],re.I))
        review.update(hypothesis=angle, question=question, cheaper_option=alternative)
        leaders, route = access([p for p in pages if not policy_url(p.url)], domain, plan["name"])
        result.update(review_queue="priority" if priority(best) else "needs_evidence",
                      source_record=plan["source"], source=best, commercial=review,
                      leaders=leaders, role_inbox=route)
    result["status"] = status
    # Paired first-page rule baseline, using the exact snapshot already retrieved.
    first = pages[:1] if attempts and attempts[0]["outcome"] == "read" else []
    result["first_page_rule"] = any(h["category"] != "manual_approval" and not
        any(rx.search(h["excerpt"]) for rx in (STALE, VETO, TEMPORARY))
        for h in research_hints(domain, first))
    return result


def run(rows, excluded, fetcher, limit, judge=None, pages=3):
    pool = list(plans(rows, excluded))
    results, stats = [], defaultdict(Counter)
    for plan in pool[:limit]:
        item = investigate(plan, fetcher, judge, pages)
        results.append(item)
        counts = stats[plan["source"]]
        counts["domains"] += 1
        if plan["source"] == "web":
            group = "strong" if plan["origins"][0].get("search_strength") == 2 else "exploratory"
            counts[group + "_visited"] += 1
            counts[group + "_findings"] += int(bool(item["findings"]))
        counts["requests"] += len(item["attempts"])
        counts["read"] += sum(a["outcome"] == "read" for a in item["attempts"])
        counts["first_rule"] += int(item["first_page_rule"])
        counts["new_rule"] += int(any(f["category"] != "model_hypothesis" for f in item["findings"]))
        counts[item["status"]] += 1
        counts["recovered"] += int(item["status"] != "unreachable" and item["attempts"][0]["outcome"] != "read")
        counts["policy_only"] += int(bool(item["findings"]) and all(f["policy_only"] for f in item["findings"]))
        counts["priority"] += int(item.get("review_queue") == "priority")
        counts["direct_published"] += int(any(p.get("published_email") for p in item.get("leaders", [])))
        counts["gained"] += int(not item["first_page_rule"] and bool(item["findings"]))
        counts["lost"] += int(item["first_page_rule"] and not item["findings"])
    pending = {p["domain"] for p in pool[limit:]}
    results.sort(key=lambda row: (row.get("review_queue") != "priority",
                                   row["status"] != "research_only",
                                   not any(p.get("published_email") for p in row.get("leaders", [])),
                                   not row.get("role_inbox")))
    return dict(pool=len(pool), results=results, summary=dict(stats),
                pending=[r for r in rows if canonical_domain(r.get("url")) in pending
                         and safe(r["url"], canonical_domain(r["url"]))],
                visited_domains=sorted({p["domain"] for p in pool[:limit]}))


def resume(previous, excluded):
    # No saved decision bypasses plans(), page validation or the current exclusions.
    visited = set(previous["visited_domains"])
    completed = [q for q in PHRASES if q in previous.get("sources", {}).get("done", [])]
    rows = [r for r in previous["pending"] if r.get("source") in
            {"archive", "current", "web", "Wikidata", "Open Brewery DB"}]
    return rows, visited | excluded, completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path)
    parser.add_argument("--continue-from", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--current-only", action="store_true")
    mode.add_argument("--web", action="store_true", help="Anonymous current web search and optional current CSV, no archive")
    parser.add_argument("--exclude", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gguf", type=Path)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--pages", type=int, default=3)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if (not 1 <= args.limit <= 100 or not 1 <= args.pages <= 5 or not 0 <= args.offset <= 100
            or args.out.exists() or (args.current_only and not (args.current or args.continue_from))):
        parser.error("check input, new output path, limit 1–100, pages 1–5 and offset 0–100")
    os.umask(0o077)
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(s.strip()) for s in args.exclude.read_text().splitlines() if s.strip()}
        if None in excluded:
            parser.error("invalid exclusion domain")
    rows, completed, visited = [], [], set()
    web_done = []
    holds = set()
    if args.continue_from:
        previous = json.loads(args.continue_from.read_text(encoding="utf-8"))
        visited.update(previous["visited_domains"])
        holds.update(previous.get("held_domains", []))
        web_done = previous.get("sources", {}).get("web_done", [])
        rows, excluded, completed = resume(previous, excluded)
    if args.current:
        with args.current.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if "url" not in (reader.fieldnames or []):
                parser.error("current CSV requires a url column")
            rows.extend(current_rows(reader))
    if not os.environ.get("SSL_CERT_FILE") and not os.environ.get("SSL_CERT_DIR"):
        try:
            import certifi
        except ImportError:
            pass
        else:
            os.environ["SSL_CERT_FILE"] = certifi.where()
    judge = None
    if args.gguf:
        from .compact_judge import CompactJudge
        judge = CompactJudge(args.gguf)
    sources = {"done":completed,"web_done":web_done}
    parked = []
    if args.web:
        parked = [r for r in rows if r["source"] not in {"web","current"}]
        rows = [r for r in rows if r["source"] in {"web","current"}]
        seeds, web = search_web(web_done)
        sources.update(web_done=web.pop("done"), web=web)
        rows.extend(seeds)
    elif args.current_only:
        parked = [r for r in rows if r["source"] != "current"]
        rows = [r for r in rows if r["source"] == "current"]
    else:
        parked = [r for r in rows if r["source"] == "web"]
        rows = [r for r in rows if r["source"] != "web"]
        seeds, sources = discover(args.offset, completed)
        sources["web_done"] = web_done
        rows.extend(seeds)
    holds.update(canonical_domain(r.get("url")) for r in rows if r.get("review_state") == "hold")
    holds.discard(None)
    report = run(rows, excluded | holds, ObservedFetcher(timeout=8), args.limit, judge, args.pages)
    report["held_domains"] = sorted(holds)
    report["pending"].extend(parked)
    report["sources"] = sources
    report["visited_domains"] = sorted(visited | set(report["visited_domains"]))
    report["incomplete"] = sources["web"]["blocked"] if args.web else bool(not args.current_only and (sources["completed_queries"] != len(PHRASES)
                                             or "blocked" in sources.values()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2)
    print("providers", json.dumps({k:v for k,v in sources.items() if k not in {"done","web_done"}}))
    print("research", json.dumps({k:v for k,v in report.items() if k in {"pool","summary","incomplete"}}))
    if report["incomplete"] or not report["results"]:
        raise SystemExit("Partial discovery or empty pool. Review saved output.")


if __name__ == "__main__":
    main()
