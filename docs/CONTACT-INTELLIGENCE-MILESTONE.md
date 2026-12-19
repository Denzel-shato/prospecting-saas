# Milestone 7 — first-party contact intelligence

**Status:** implementation ready for automated validation.

## Purpose

Move beyond finding a company and identifying a likely decision-maker. Establish whether the company publishes a legitimate business route that can be used for a later human-approved introduction.

## What is now captured

For each researched company, the pipeline inspects only first-party page snapshots already collected under the existing polite fetch and robots controls.

- **Public role-based business inboxes:** only visibly published role addresses such as `info@`, `hello@`, `contact@`, `sales@`, `support@`, `office@`, `operations@`, and `partnerships@`.
- **Public contact pages:** first-party pages whose paths identify a contact route.
- **Provenance:** source URL, fetched timestamp and a short excerpt for published inboxes.
- **Status:** `published_unverified`. The address was published on the company's own site; mailbox existence and deliverability have NOT been verified.
- **Decision-maker attribution:** the existing conservative first-party person extraction remains separate. A named person is not proof of a direct email address.

## Deliberate exclusions

- No guessed email patterns, role-to-person address construction, permutations or third-party enrichment.
- No personal mailboxes are collected. This first pass only records a small allowlist of generic business inboxes.
- No addresses are accepted from third-party directory pages, testimonials, client sections, editorial blocks or unrelated domains.
- No mailbox verification is claimed from syntax, website publication, or an MX record.
- No messages are sent and no recipient is made send-ready by this feature.

## Contact status meanings

| Status | Meaning |
|---|---|
| `public_route_found` | A first-party contact page or role inbox was found. |
| `published_unverified` | A role inbox appears on the first-party site; mailbox deliverability is unknown. |
| `not_verified` | No independent mailbox verification has been completed. |
| `no_public_route_found` | No supported route was found in the pages fetched. This is not proof no route exists. |

The report now shows public route and inbox counts, names published inboxes as unverified, and keeps them separate from the decision-maker record.

## Human verification before any future sending

A human reviewer must still confirm:
1. The route is current and appropriate for business correspondence.
2. The address is independently verified using an approved method.
3. The recipient and jurisdiction are eligible for the proposed outreach.
4. Suppression and opt-out records have been checked.
5. The exact message has passed the selected individual or immutable batch approval mode.

The current labels support route, email, jurisdiction and recipient-type review. They are not automatically filled by extraction.

## Validation and boundaries

The feature is offline-testable and adds no paid provider, API key, hosting spend, mailbox integration or sending capability. Existing sender safeguards and the $0 initial budget remain unchanged.
