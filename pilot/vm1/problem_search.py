"""Free indexed discovery. Archive hits are leads only, never proof of a current problem."""
import errno
import html
import re
import time
from urllib.parse import urlencode

from .discovery import ApiClient, DiscoveryBlocked
from .guard import FREE_KEYLESS, require_zero_cost

QUERIES = (
    '"our website is not linked" inventory',
    '"our website is not connected" inventory',
    '"we cannot respond to all" requests',
    '"we are unable to return all" calls',
    '"we cannot keep track of" orders',
    '"our website does not reflect" inventory',
    '"not linked in real time" "shop sales"',
)


class ArchiveClient(ApiClient):
    ALLOWED_HOSTS = frozenset({"arquivo.pt"})


def search(client=None, sleep=time.sleep, phrases=QUERIES):
    require_zero_cost("arquivo_pt", FREE_KEYLESS)
    client = client or ArchiveClient(timeout=30, max_bytes=2_000_000)
    rows, queries = [], []
    retry_available = True
    for i, query in enumerate(phrases):
        if i:
            sleep(2)
        url = "https://arquivo.pt/textsearch?" + urlencode(
            {"q": query, "maxItems": 50, "fields": "originalURL,snippet,tstamp", "snippetMaxLength": 500})
        try:
            try:
                payload = client.request_json("GET", url)
            except DiscoveryBlocked as failure:
                cause = failure.__cause__
                transient = isinstance(cause, TimeoutError) or (
                    isinstance(cause, OSError) and cause.errno in
                    {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNRESET, errno.ETIMEDOUT})
                if not retry_available or not transient:
                    raise
                retry_available = False
                sleep(10)
                payload = client.request_json("GET", url)
            hits = payload.get("response_items") if isinstance(payload, dict) else None
            if not isinstance(hits, list):
                raise DiscoveryBlocked("unexpected search response")
        except DiscoveryBlocked as exc:
            queries.append({"query": query, "error": str(exc)})
            break
        queries.append({"query": query, "hits": len(hits)})
        for hit in hits[:50]:
            if not isinstance(hit, dict):
                continue
            url, snippet = hit.get("originalURL"), hit.get("snippet")
            if not isinstance(url, str) or not isinstance(snippet, str):
                continue
            plain = html.unescape(re.sub(r"<[^>]*>", "", snippet))
            rows.append({"url": url, "excerpt": " ".join(plain.split()),
                         "archive_timestamp": hit.get("tstamp"), "query": query})
    return rows, queries
