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


OPERATIONS = re.compile(
    r"\b(?:shipping|returns?|faq|delivery|store|policy|fulfillment|fulfilment|ordering|"
    r"in stock|out of stock|cancellations?|refunds?|online shop|customer service|availability)\b",re.I)
EXCLUDE = re.compile(r"\b(?:webinar|plugin|extensions?|consultants?|solution provider|demo|"
                     r"tutorial|case study|whitepaper|integration platform|software|inventory management|"
                     r"wikipedia|forums?|knowledge base|user guide|api|developer)\b",re.I)


def strength(url, title, text):
    """A weak snippet can justify a visit but cannot supply evidence."""
    if signal(text):
        return 2
    context = " ".join((title, text, urlsplit(url).path.replace("-"," ")))
    if NOISE.search(context) or EXCLUDE.search(context):
        return 0
    if OPERATIONS.search(context) and (SUPPLY.search(context) or WORK.search(context)):
        return 1
    return 0


class WebIndex(ApiClient):
    ALLOWED_HOSTS = frozenset({"api.mwmbl.org"})


def search_web(completed=(), client=None, sleep=time.sleep, queries=QUERIES):
    require_zero_cost("mwmbl_anonymous", FREE_KEYLESS)
    client = client or WebIndex(timeout=15, max_bytes=1_500_000)
    done = [q for q in queries if q in completed]
    by_url = {}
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
            if not canonical_domain(target):
                continue
            title = hit.get("title") if isinstance(hit.get("title"), str) else ""
            level = strength(target, title, text)
            if level > by_url.get(target, {}).get("search_strength", 0):
                by_url[target] = dict(url=target, query=query, source="web", excerpt=text,
                                      searched_at=stamp, search_strength=level)
        done.append(query)
    rows = list(by_url.values())
    counts["matched"] = sum(r["search_strength"] == 2 for r in rows)
    counts["exploratory"] = len(rows) - counts["matched"]
    return rows, counts


def brief():
    """Portable task for a researcher with current web search access."""
    print("""Search each phrase below and open the business's own page. Check whether the
business describes its own current workflow. Exclude software vendors selling a
remedy, third-party anecdotes, resolved issues and temporary events. Look for a
specific operational consequence and a named owner or operations lead on a
separate first-party page. Do not guess names, addresses, budgets or lost sales.

Return a private UTF-8 CSV with one row per business and these columns
name,review_state,observation,question,buyer_note,url,additional_source,reviewed_on,source_crawl,commercial_fit,query

Use the exact HTTPS evidence URL. Record the date of review, the search provider's
crawl age if available and the original query. Use Investigate for concrete gaps,
Recheck source for older material, Lower priority for routine disclaimers and Hold
for unresolved contradictions. Mark commercial_fit Unverified. Write an original
summary and one specific follow-up question. Do not contact anyone.
""")
    for query in QUERIES:
        print(query)


if __name__ == "__main__":
    brief()
