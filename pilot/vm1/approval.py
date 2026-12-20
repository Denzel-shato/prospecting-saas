"""Fail-closed outreach eligibility, suppression and immutable human approvals.

This module deliberately does not send email. It creates auditable approval records
for a later delivery adapter. Legal eligibility is a human-reviewed campaign decision,
not an automated legal conclusion.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

_EMAIL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
YES = {"y", "yes", "true", "1"}
GENESIS = "0" * 64


def normalize_email(value: str) -> str:
    email = (value or "").strip().lower()
    if not _EMAIL.fullmatch(email) or ".." in email or email.endswith("."):
        raise ValueError("invalid email syntax")
    local, domain = email.rsplit("@", 1)
    if local.startswith(".") or local.endswith(".") or "." not in domain:
        raise ValueError("invalid email syntax")
    return email


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _yes(value) -> bool:
    return str(value or "").strip().lower() in YES


class LedgerIntegrityError(RuntimeError):
    pass


class SuppressionLedger:
    """Local append-only, hash-chained suppression ledger. Never auto-removes entries."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows, previous = [], GENESIS
        for number, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                payload = {k: v for k, v in row.items() if k not in {"previous_hash", "entry_hash"}}
            except (ValueError, TypeError) as exc:
                raise LedgerIntegrityError(f"invalid suppression ledger row {number}") from exc
            if row.get("previous_hash") != previous or row.get("entry_hash") != _digest(
                {"previous_hash": previous, "payload": payload}
            ):
                raise LedgerIntegrityError(f"suppression ledger integrity failure at row {number}")
            previous = row["entry_hash"]
            rows.append(row)
        return rows

    def add(self, email: str, *, reason: str, source: str, recorded_at: str) -> dict:
        address = normalize_email(email)
        if not reason.strip() or not source.strip() or not recorded_at.strip():
            raise ValueError("reason, source and recorded_at are required")
        rows = self.entries()
        if any(r["email"] == address for r in rows):
            return {"email": address, "status": "already_suppressed"}
        previous = rows[-1]["entry_hash"] if rows else GENESIS
        payload = {"email": address, "reason": reason.strip(), "source": source.strip(),
                   "recorded_at": recorded_at.strip()}
        row = {**payload, "previous_hash": previous,
               "entry_hash": _digest({"previous_hash": previous, "payload": payload})}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        return {"email": address, "status": "suppressed", "entry_hash": row["entry_hash"]}

    def contains(self, email: str) -> bool:
        address = normalize_email(email)
        return any(row["email"] == address for row in self.entries())


@dataclass(frozen=True)
class Eligibility:
    eligible: bool
    email: str | None
    blockers: tuple[str, ...]
    checks: dict


def assess_recipient(prospect: dict, labels: dict, suppression: SuppressionLedger) -> Eligibility:
    """Fail closed. Human-supplied labels are required for verification and compliance gates."""
    ci = prospect.get("contact_intelligence") or {}
    inboxes = ci.get("public_business_inboxes") or []
    candidate = next((x for x in inboxes if x.get("email")), None)
    blockers: list[str] = []
    email = None
    if candidate:
        try:
            email = normalize_email(candidate["email"])
        except ValueError:
            blockers.append("invalid_email_syntax")
    else:
        blockers.append("no_published_business_inbox")

    published_status = candidate.get("status") if candidate else None
    if published_status != "published_unverified":
        blockers.append("no_supported_first_party_publication_status")

    verified_email = ""
    try:
        verified_email = normalize_email(labels.get("verified_email", ""))
    except ValueError:
        pass
    checks = {
        "email_verified": (_yes(labels.get("email_verified"))
                           and bool(email) and verified_email == email
                           and bool(str(labels.get("email_verification_source") or "").strip())),
        "contact_route_confirmed": _yes(labels.get("contact_route_confirmed")),
        "jurisdiction_cleared": _yes(labels.get("jurisdiction_cleared")),
        "recipient_type_cleared": _yes(labels.get("recipient_type_cleared")),
    }
    for field, passed in checks.items():
        if not passed:
            blockers.append(f"{field}_not_human_cleared")
    if email:
        try:
            if suppression.contains(email):
                blockers.append("suppressed")
        except LedgerIntegrityError:
            blockers.append("suppression_ledger_integrity_failure")
            raise
    return Eligibility(not blockers, email, tuple(blockers), checks)


def message_snapshot(*, campaign_id: str, prospect: dict, email: str,
                     subject: str, body: str, sender_identity: str,
                     reply_to: str | None = None) -> dict:
    fields = [campaign_id, email, subject, body, sender_identity]
    if any(not isinstance(x, str) or not x.strip() for x in fields):
        raise ValueError("campaign, recipient, subject, body and sender identity are required")
    if "\\{\\{" in body or "{{" in body:
        raise ValueError("unresolved message placeholders")
    if re.search(r"(?i)unsubscribe|opt[- ]out|stop receiving", body) is None:
        raise ValueError("message must include a clear opt-out instruction")
    normalized_reply_to = normalize_email(reply_to) if reply_to else None
    return {
        "campaign_id": campaign_id,
        "domain": prospect.get("domain"),
        "recipient": normalize_email(email),
        "subject": subject,
        "body": body,
        "sender_identity": sender_identity,
        "reply_to": normalized_reply_to,
    }


def approve_individual(*, campaign_id: str, prospect: dict, labels: dict,
                       suppression: SuppressionLedger, subject: str, body: str,
                       sender_identity: str, approved_by: str, approved_at: str,
                       reply_to: str | None = None) -> dict:
    eligibility = assess_recipient(prospect, labels, suppression)
    if not eligibility.eligible or not eligibility.email:
        raise ValueError("recipient not eligible: " + ", ".join(eligibility.blockers))
    if not approved_by.strip() or not approved_at.strip():
        raise ValueError("approver and approval timestamp are required")
    snapshot = message_snapshot(campaign_id=campaign_id, prospect=prospect,
                                email=eligibility.email, subject=subject, body=body,
                                sender_identity=sender_identity, reply_to=reply_to)
    return {
        "approval_type": "individual",
        "campaign_id": campaign_id,
        "approved_by": approved_by,
        "approved_at": approved_at,
        "recipient": eligibility.email,
        "message": snapshot,
        "message_sha256": _digest(snapshot),
        "status": "approved_not_sent",
    }


def approve_batch(*, campaign_id: str, items: list[dict], suppression: SuppressionLedger,
                  approved_by: str, approved_at: str) -> dict:
    """Approve one exact batch atomically. Any ineligible item rejects the entire batch."""
    if not items:
        raise ValueError("batch must contain at least one message")
    if not approved_by.strip() or not approved_at.strip():
        raise ValueError("approver and approval timestamp are required")
    snapshots, seen = [], set()
    for item in items:
        eligibility = assess_recipient(item["prospect"], item["labels"], suppression)
        if not eligibility.eligible or not eligibility.email:
            raise ValueError(f"{item.get('prospect', {}).get('domain', 'unknown')}: "
                             + ", ".join(eligibility.blockers))
        if eligibility.email in seen:
            raise ValueError("duplicate recipient in batch")
        seen.add(eligibility.email)
        snapshots.append(message_snapshot(
            campaign_id=campaign_id, prospect=item["prospect"], email=eligibility.email,
            subject=item["subject"], body=item["body"], sender_identity=item["sender_identity"],
            reply_to=item.get("reply_to")))
    batch = {"campaign_id": campaign_id, "messages": snapshots}
    return {
        "approval_type": "batch",
        "campaign_id": campaign_id,
        "approved_by": approved_by,
        "approved_at": approved_at,
        "message_count": len(snapshots),
        "batch_sha256": _digest(batch),
        "messages": snapshots,
        "status": "approved_not_sent",
    }


def approve_campaign(*, mode: str, campaign_id: str, items: list[dict],
                     suppression: SuppressionLedger, approved_by: str,
                     approved_at: str) -> dict:
    """Apply the campaign's configured approval mode; no implicit mode switching."""
    if mode == "individual":
        if len(items) != 1:
            raise ValueError("individual approval requires exactly one message")
        item = items[0]
        return approve_individual(
            campaign_id=campaign_id, prospect=item["prospect"], labels=item["labels"],
            suppression=suppression, subject=item["subject"], body=item["body"],
            sender_identity=item["sender_identity"], approved_by=approved_by,
            approved_at=approved_at, reply_to=item.get("reply_to"))
    if mode == "batch":
        return approve_batch(campaign_id=campaign_id, items=items, suppression=suppression,
                             approved_by=approved_by, approved_at=approved_at)
    raise ValueError("approval mode must be 'individual' or 'batch'")


def verify_approval(record: dict) -> bool:
    if record.get("status") != "approved_not_sent":
        return False
    if record.get("approval_type") == "individual":
        return record.get("message_sha256") == _digest(record.get("message") or {})
    if record.get("approval_type") == "batch":
        batch = {"campaign_id": record.get("campaign_id"), "messages": record.get("messages")}
        return (record.get("message_count") == len(record.get("messages") or [])
                and record.get("batch_sha256") == _digest(batch))
    return False
