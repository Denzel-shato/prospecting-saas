"""First-party leadership cards, separate from mailbox verification."""
import re
from dataclasses import replace

from .canon import canonical_domain
from .contacts import _EMAIL, _BAD_CONTEXT, extract_public_contacts
from .context import block_is_third_party, page_kind, NON_SELF_KINDS
from .evidence import verify_excerpt_parts
from .outreach import route_for
from .people import find_decision_makers


def access(pages, domain, name):
    pages = [p for p in pages if domain and canonical_domain(p.url) == domain]
    leaders = []

    def strip_contact(block):
        hits = list(_EMAIL.finditer(block))
        if len(hits) == 1 and hits[0].end() == len(block):
            return block[:hits[0].start()].rstrip(" |,-–—:")
        return block

    # Parse role labels without a trailing mailbox, then validate against the untouched page.
    cards = [replace(p, page=replace(p.page,
             blocks=[strip_contact(x) for x in p.page.blocks],
             people_blocks=[strip_contact(x) for x in p.page.people_blocks])) for p in pages]
    for person in find_decision_makers(cards, company_key=domain, company_name=name):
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
