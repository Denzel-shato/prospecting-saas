"""Conservative extraction of explicit, first-party operational-friction statements.

These are research leads, not proof of buying intent, financial loss, or a confirmed need.
Only self-referential statements on first-party, non-editorial pages qualify. Missing signals
remain unknown; absence of a signal is never evidence that operations are healthy.
"""
from __future__ import annotations

import re

from .context import NON_SELF_KINDS, UNRELIABLE_CTX
from .evidence import Evidence, PageSnapshot, _ev, _items

# Each detector requires a company/team subject and an explicit friction phrase in one short block.
# Do not add generic feature/marketing phrases ("streamline your workflow", "integrates with X").
_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    (
        "manual_data_handling",
        re.compile(
            r"\b(?:we|our team|our staff|our process)\b[^.!?]{0,100}?"
            r"\b(?:still uses? spreadsheets?|manually (?:enter|copy|transfer|track|process|reconcile)|"
            r"manual data entry|re-?enter(?:ing)? data|re-?key(?:ing)? data|copy data between)\b",
            re.I,
        ),
    ),
    (
        "integration_gap",
        re.compile(
            r"\b(?:our|we use|we have|we rely on)\b[^.!?]{0,100}?"
            r"\b(?:systems?|tools?|platforms?|software)\b[^.!?]{0,60}?"
            r"\b(?:do not|don't|cannot|can't|does not|doesn't)\b[^.!?]{0,35}?"
            r"\b(?:sync|integrate|connect|share data|communicate)\b",
            re.I,
        ),
    ),
    (
        "operational_delay_or_backlog",
        re.compile(
            r"\b(?:we|our team|our customers?|our operations?)\b[^.!?]{0,100}?"
            r"\b(?:face delays?|experience delays?|have a backlog|are backlogged|"
            r"miss appointments?|miss orders?|struggle to keep up|bottleneck|"
            r"takes? (?:us|our team) (?:hours?|days?) to)\b",
            re.I,
        ),
    ),
)

_NEGATED_AFTER = re.compile(
    r"\b(?:no longer|not anymore|no longer need|have stopped|stopped using|resolved|fixed)\b",
    re.I,
)


def extract_operational_friction(company_key: str, snaps: list[PageSnapshot]) -> list[Evidence]:
    """Return at most one explicit first-party friction item per category.

    Only non-third-party, non-editorial, non-documentation, non-career and non-legal
    page content is eligible. Every item keeps its exact source URL, fetch timestamp
    and a short excerpt via the shared evidence constructor.
    """
    found: dict[str, Evidence] = {}
    for snap in snaps:
        for text, _index, kind, ctx, third_party in _items(snap):
            if third_party or (ctx & UNRELIABLE_CTX) or kind in NON_SELF_KINDS:
                continue
            for category, pattern in _PATTERNS:
                if category in found:
                    continue
                match = pattern.search(text)
                if not match:
                    continue
                sentence_start = max(text.rfind(".", 0, match.start()),
                                     text.rfind("!", 0, match.start()),
                                     text.rfind("?", 0, match.start())) + 1
                sentence = text[sentence_start:match.end()]
                if _NEGATED_AFTER.search(sentence):
                    continue
                found[category] = _ev(
                    company_key,
                    "signal:operational_friction",
                    category,
                    snap,
                    text,
                    match,
                    "explicit first-party operational-friction statement; research lead only, "
                    "not proof of purchase intent, financial loss or willingness to buy",
                )
    return list(found.values())


# Hints for human research only. Never feed these into company scoring or drafts.
_RESEARCH_HINTS = {
    "inventory_disconnect": re.compile(
        r"\bour (?:website|online store) does not reflect (?:our |the )?(?:in[- ]store |store |live |real[- ]time )?(?:inventory|stock)\b|"
        r"\bour (?:in[- ]store |store )?inventory is not reflected online\b|"
        r"\bour products are not linked in real time with our shop sales\b|"
        r"\bour (?:website(?: inventory)?|online (?:store|shop)) (?:is not|isn't|isn’t) "
        r"(?:linked|connected|synced) (?:with|to) (?:our |the )?"
        r"(?:(?:suppliers?|vendors?)[’']? )?(?:live )?(?:inventory|stock)\b", re.I),
    "intake_overload": re.compile(
        r"\bwe (?:were not able to|are unable to|cannot|couldn't|can't) (?:keep track of|return|respond to)"
        r" (?:all |every |all of the )?(?:messages?|calls?|requests?|orders?|enquir(?:y|ies)|inquir(?:y|ies))\b", re.I),
    "manual_approval": re.compile(
        r"\bwe manually review (?:and (?:approve|confirm) )?(?:(?:your|every|all|each) )?"
        r"(?:appointments?|bookings?|requests?|reservations?|each one)\b", re.I),
}


def research_hints(company_key, snapshots):
    from .canon import canonical_domain
    from .evidence import verify_evidence
    from urllib.parse import urlsplit
    found = {}
    for snap in snapshots:
        if not canonical_domain(company_key) or canonical_domain(snap.url) != canonical_domain(company_key):
            continue
        for text, index, kind, ctx, third_party in _items(snap):
            # The general classifier treats "customer-service" as customer work.
            # Allow only these exact support paths here, never in scoring.
            service_page = kind == "work" and urlsplit(snap.url).path.rstrip("/").lower() in {
                "/customer-service", "/pages/customer-service"}
            if index < 0 or third_party or ctx & UNRELIABLE_CTX or (kind in NON_SELF_KINDS and not service_page):
                continue
            if _NEGATED_AFTER.search(text):
                continue
            for category, pattern in _RESEARCH_HINTS.items():
                if category in found:
                    continue
                match = pattern.search(text)
                if not match:
                    continue
                if category == "manual_approval" and not re.search(
                        r"\b(?:bookings?|appointments?|reservations?|requests?)\b", text, re.I):
                    continue
                ev = _ev(company_key, "review:unconfirmed_workflow", category, snap, text, match)
                if "@" in ev.excerpt:
                    ev.excerpt = match.group()
                    ev.excerpt_parts = [ev.excerpt]
                if verify_evidence(ev, {snap.url: snap.page}):
                    found[category] = {"category": category, "source_url": snap.url,
                                       "excerpt": ev.excerpt, "fetched_at": snap.fetched_at,
                                       "status": "needs_current_evidence"}
    return list(found.values())
