# Milestone 8 — Compliance gates, suppression and approval

**Status:** implemented; automated validation pending.

## Scope

This phase adds the safety and human-control layer between researched prospects and any future delivery adapter. It does not send email or connect to a mailbox provider.

## Recipient eligibility is fail-closed

A prospect is eligible for approval only when all of these are true:

1. A first-party published role-based inbox exists.
2. A human has verified the **exact same email address** shown in the prospect record.
3. The verification source is recorded by the reviewer.
4. The public contact route is human-confirmed.
5. Jurisdiction is human-cleared for the campaign and intended recipient.
6. Recipient type is human-cleared.
7. The address is absent from the suppression ledger.
8. The suppression ledger passes its hash-chain integrity check.

An empty label, unknown value, stale status, mismatch or suppression-ledger integrity error blocks approval. Publication on a website is not mailbox verification. These checks are recorded evidence, not legal advice or an automated legal conclusion.

## Suppression ledger

`vm1.approval.SuppressionLedger` maintains a local append-only JSONL record with:
- normalized email address,
- reason and source,
- recorded timestamp,
- previous-entry hash and entry hash.

Duplicate additions are idempotent. Every read validates the chain. A malformed or tampered ledger raises an integrity error and must fail closed. Entries are never silently removed; corrections require an explicit, auditable process outside this module.

The operator must protect and back up the ledger file. Hash chaining detects edits and reordering; it does not protect against deletion of the entire file or compromise of the host.

## Approval modes

Each campaign calls `approve_campaign` with exactly one configured mode:

- **individual** — exactly one eligible message is approved at a time.
- **batch** — the complete selected set is validated atomically. If one recipient fails a gate, the entire batch is rejected. Duplicate recipients are rejected.

There is no implicit fallback or silent mode switching.

## Immutable approval snapshot

Approval records freeze:
- campaign ID,
- recipient address,
- domain,
- sender identity,
- exact subject and body,
- approver and approval timestamp,
- SHA-256 fingerprint.

Batch approval fingerprints the exact ordered message set. Editing a subject, body, recipient, sender or batch membership invalidates the approval fingerprint; the revised content must be reviewed and approved again.

Unresolved template placeholders and messages without a clear opt-out instruction are blocked.

## Still deliberately not implemented

- No SMTP, Gmail, SendGrid or other delivery connector.
- No automatic email verification or deliverability claim.
- No legal determination by country. Jurisdiction and recipient type remain human review gates; counsel or an authoritative compliance process may be needed for the applicable markets.
- No automatic approval, scheduling, retry, or sending.
- No claim that an approval record alone authorizes sending.

Before any delivery feature is added, it must re-check suppression and approval immediately before dispatch, prevent replay of an approval, record delivery outcomes, and preserve opt-outs across campaigns.
