"""Keyless current-index discovery. Results are pointers, never verified claims."""
import re
import time
from urllib.parse import urlencode, urlsplit

from .canon import canonical_domain
from .discovery import ApiClient, DiscoveryBlocked
from .fetch import utc_now_iso
from .guard import FREE_KEYLESS, require_zero_cost

QUERIES = (
    '"our inventory is not updated in real time"',
    '"our website is not linked" inventory',
    '"our stock levels" "not updated in real time"',
    '"our website does not reflect" stock availability',
    '"our inventory is not live" order',
    '"our store is not synced" inventory',
    '"manually enter" orders invoices',
    '"we cannot keep track" requests',
    '"our calendars" "double bookings"',
    '"we manually reconcile" orders',
    '"orders" "manually transfer" system',
    '"we have to manually" reservations',
)
POLICY = re.compile(r"/(?:terms(?:-and)?-conditions|terms-of-service|terms|legal)/?$", re.I)
SUPPLY = re.compile(r"\b(?:stock|inventory|availability|storefront|backorders?)\b", re.I)
DISCONNECT = re.compile(
    r"\b(?:not (?:updated (?:in )?|in )?(?:a )?[‘’“”\"]?(?:live|real[ -]time)|"
    r"not (?:automatically )?(?:linked|synced|connected|synchroni[sz]ed|reflect)|"
    r"not operate on a live|out of sync|updated only (?:daily|weekly))\b", re.I)
WORK = re.compile(r"\b(?:orders?|billing|invoices?|requests?|bookings?|reservations?|payments?)\b",re.I)
ISSUE = re.compile(r"\b(?:manually|re-?enter|double book(?:ed|ings?)|cannot keep track|duplicate)\b",re.I)
FIRST = re.compile(r"\b(?:we|our|us)\b",re.I)
NOISE = re.compile(r"\b(?:our clients|we help|free trial|case study|how to|your customers|"
                   r"your inventory|demo request|our software|we used to|no longer)\b",re.I)


def signal(text):
    if not FIRST.search(text) or NOISE.search(text):
        return None
    if SUPPLY.search(text) and DISCONNECT.search(text):
        return "stock"
    if WORK.search(text) and ISSUE.search(text):
        return "workflow"
    return None


def policy_url(url):
    return bool(POLICY.search(urlsplit(url).path))


class WebIndex(ApiClient):
    ALLOWED_HOSTS = frozenset({"api.mwmbl.org"})


def search_web(completed=(), client=None, sleep=time.sleep, queries=QUERIES):
    require_zero_cost("mwmbl_anonymous", FREE_KEYLESS)
    client = client or WebIndex(timeout=15, max_bytes=1_500_000)
    done = [q for q in queries if q in completed]
    rows, seen = [], set()
    counts = dict(requests=0, hits=0, malformed=0, matched=0, blocked=False, done=done)
    for query in queries:
        if query in done:
            continue
        if counts["requests"]:
            sleep(1.2)
        counts["requests"] += 1
        url = "https://api.mwmbl.org/api/v2/search/?" + urlencode({"q":query})
        try:
            response = client.request_json("GET", url)
            hits = response.get("results") if isinstance(response, dict) else None
            if not isinstance(hits, list):
                raise DiscoveryBlocked("invalid web index response")
        except DiscoveryBlocked:
            counts["blocked"] = True
            break
        stamp = utc_now_iso()
        counts["hits"] += len(hits)
        for hit in hits[:50]:
            if not isinstance(hit, dict) or not all(isinstance(hit.get(k),str) for k in ("url","content")):
                counts["malformed"] += 1
                continue
            target, text = hit["url"].strip(), " ".join(hit["content"].split())[:1200]
            if not canonical_domain(target) or target in seen or not signal(text):
                continue
            seen.add(target)
            rows.append(dict(url=target, query=query, source="web", excerpt=text, searched_at=stamp))
        done.append(query)
    counts["matched"] = len(rows)
    return rows, counts
