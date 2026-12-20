"""Aggregate stage counts without emitting the pages or archive excerpts."""
from collections import Counter
from datetime import datetime, timezone

from .canon import canonical_domain
from .fetch import PoliteFetcher


class ObservedFetcher(PoliteFetcher):
    def fetch(self, url):
        result = super().fetch(url)
        error = result.error or ""
        if error.startswith("robots:"):
            code = "robots_unavailable" if "unreachable" in error else "robots_policy"
        elif error.startswith("non_html:"):
            code = "non_html"
        elif error == "too_large":
            code = "too_large"
        elif error.startswith("http_") and error[5:].isdigit():
            code = error
        elif error.startswith("unsafe_url"):
            code = "dns_or_url"
        elif error.startswith("network:"):
            code = "transport"
        elif "redirect" in error or result.ok:
            code = "redirect_or_scheme"
        else:
            code = "other"
        self.failure_code = code
        return result


def route(c):
    return "both" if c["model_match"] and c["rule_match"] else "model" if c["model_match"] else "rule"


def report(rows, candidates, results, exclusion, blocked):
    audit = Counter()
    domains = set()
    for item in rows:
        reason = exclusion(item, blocked)
        audit["input."+ (reason or "eligible")] += 1
        stamp = str(item.get("archive_timestamp",""))[:4]
        if not reason:
            domains.add(canonical_domain(item["url"]))
            age = datetime.now(timezone.utc).year-int(stamp) if len(stamp)==4 and stamp.isdigit() and stamp.isascii() and int(stamp)>0 else -1
            audit["capture."+("unknown" if age<0 else "older_than_two_calendar_years" if age>2 else "recent")] += 1
    audit["eligible_domains"] = len(domains)
    for item in candidates:
        audit["selected."+route(item)] += 1
    for item in results:
        audit[route(item)+"."+item["status"]] += 1
        if "failure" in item:
            audit["failure."+item["failure"]] += 1
        if "eligible_passages" in item:
            audit["eligible_passages"] += item["eligible_passages"]
            audit["examined"] += item["passages"]
            audit["zero_eligible_sites"] += int(item["eligible_passages"]==0)
            audit["discarded_evidence"] += item["raw_evidence"] - item["valid_evidence"]
            for label,n in item["passage_counts"].items():
                audit["passage."+label] += n
        if "commercial" in item:
            reasons = item["commercial"]["hold_reasons"]
            audit["decision."+("+".join(reasons) or "inspect_first")] += 1
            audit["evidence."+item["source"]["category"]] += 1
            audit["multiple_candidates"] += int(item["valid_evidence"]>1)
    return dict(audit)
