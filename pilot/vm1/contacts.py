"""Conservative public business contact extraction from first-party snapshots.

Only role-based business inboxes visibly published on the company's own site are captured.
Personal mailboxes, guessed patterns and third-party addresses are deliberately excluded.
A published address is NOT mailbox-verified and never becomes send-ready automatically.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .canon import canonical_domain, registrable_domain
from .context import THIRD_PARTY_CTX, UNRELIABLE_CTX
from .evidence import PageSnapshot

_EMAIL = re.compile(r"(?i)(?<![\w.+-])([a-z0-9][a-z0-9._%+-]{0,63}@[a-z0-9.-]+\.[a-z]{2,})(?![\w.-])")
_ALLOWED_ROLE_LOCALPARTS = {
    "info", "hello", "contact", "sales", "support", "office", "admin", "operations",
    "partnerships", "business", "enquiries", "inquiries", "team", "enquiry",
}
_BAD_CONTEXT = set(THIRD_PARTY_CTX) | set(UNRELIABLE_CTX) | {"nav", "editorial", "client", "quote", "aside"}


def _same_company_email(address: str, company_domain: str) -> bool:
    parts = address.rsplit("@", 1)
    if len(parts) != 2:
        return False
    host = canonical_domain(parts[1])
    if not host:
        return False
    return registrable_domain(host) == registrable_domain(company_domain)


def extract_public_contacts(company_domain: str, snapshots: list[PageSnapshot]) -> dict:
    """Return first-party public routes with provenance and explicit non-verification state."""
    inboxes: dict[str, dict] = {}
    contact_pages: dict[str, dict] = {}
    for snap in snapshots:
        page = snap.page
        if not page or registrable_domain(canonical_domain(snap.url)) != registrable_domain(company_domain):
            continue
        path = urlsplit(snap.url).path.lower()
        if re.search(r"/(?:contact|contact-us|get-in-touch|reach-us)(?:/|$)", path):
            contact_pages[snap.url] = {
                "type": "contact_page", "url": snap.url, "source_url": snap.url,
                "published_on_first_party_site": True, "status": "public_route_found",
            }
        for i, excerpt in enumerate(page.blocks):
            ctx = set(page.ctx_at(i))
            if ctx & _BAD_CONTEXT:
                continue
            for match in _EMAIL.findall(excerpt):
                address = match.strip(".,;:!?()[]{}<>").lower()
                local = address.split("@", 1)[0]
                if local not in _ALLOWED_ROLE_LOCALPARTS or not _same_company_email(address, company_domain):
                    continue
                inboxes.setdefault(address, {
                    "type": "role_inbox", "email": address,
                    "source_url": snap.url, "fetched_at": snap.fetched_at,
                    "excerpt": excerpt[:200], "published_on_first_party_site": True,
                    "status": "published_unverified",
                    "verification_note": "Published on the first-party site; mailbox existence and deliverability have not been verified.",
                })
    return {
        "public_business_inboxes": sorted(inboxes.values(), key=lambda x: (x["email"], x["source_url"])),
        "public_contact_pages": sorted(contact_pages.values(), key=lambda x: x["url"]),
        "contactability": "public_route_found" if inboxes or contact_pages else "no_public_route_found",
        "email_verification": "not_verified" if inboxes else "not_available",
        "personal_emails_collected": 0,
        "guessed_emails": 0,
    }
