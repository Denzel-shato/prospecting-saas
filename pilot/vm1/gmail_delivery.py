"""Gmail API delivery for approved outreach. No automatic sending or retry.

Uses the narrow gmail.send OAuth scope, a local SQLite replay ledger, and
fail-closed suppression rechecks. The caller must explicitly invoke send_approved
after a human has approved the immutable message snapshot.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .google_tls import google_context
from .approval import LedgerIntegrityError, SuppressionLedger, normalize_email, verify_approval

TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailDeliveryError(RuntimeError):
    pass


class DeliveryReplayError(GmailDeliveryError):
    pass


@dataclass(frozen=True)
class GmailConfig:
    client_id: str
    refresh_token: str
    sender_email: str
    reply_to: str
    daily_limit: int = 10
    per_run_limit: int = 5
    database_path: str = "vm1-data/delivery.sqlite3"
    client_secret: str = ""

    @classmethod
    def from_env(cls) -> "GmailConfig":
        required = ("GMAIL_CLIENT_ID", "GMAIL_REFRESH_TOKEN",
                    "GMAIL_SENDER_EMAIL", "GMAIL_REPLY_TO")
        missing = [key for key in required if not os.environ.get(key)]
        if missing:
            raise GmailDeliveryError("missing environment settings: " + ", ".join(missing))
        try:
            daily = int(os.environ.get("GMAIL_DAILY_LIMIT", "10"))
            per_run = int(os.environ.get("GMAIL_PER_RUN_LIMIT", "5"))
        except ValueError as exc:
            raise GmailDeliveryError("Gmail limits must be integers") from exc
        if not 1 <= daily <= 100 or not 1 <= per_run <= daily:
            raise GmailDeliveryError("limits must satisfy 1 <= per-run <= daily <= 100")
        return cls(
            client_id=os.environ["GMAIL_CLIENT_ID"],
            refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
            sender_email=normalize_email(os.environ["GMAIL_SENDER_EMAIL"]),
            reply_to=normalize_email(os.environ["GMAIL_REPLY_TO"]),
            client_secret=os.environ.get("GMAIL_CLIENT_SECRET", ""),
            daily_limit=daily,
            per_run_limit=per_run,
            database_path=os.environ.get("GMAIL_DELIVERY_DB", "vm1-data/delivery.sqlite3"),
        )


class DeliveryLedger:
    """Local replay protection and audit trail. Ambiguous attempts are never auto-retried."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    approval_key TEXT PRIMARY KEY,
                    campaign_id TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempted_at TEXT NOT NULL,
                    completed_at TEXT,
                    gmail_message_id TEXT,
                    detail TEXT
                )
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def _used(db, now):
        cutoff = (now - timedelta(hours=24)).isoformat()
        return db.execute("""
            SELECT COUNT(*) FROM deliveries
            WHERE status IN ('sent','dispatching','outcome_unknown')
            AND julianday(COALESCE(completed_at, attempted_at)) >= julianday(?)
        """, (cutoff,)).fetchone()[0]

    def claim(self, key, campaign_id, recipient, now, daily_limit=100):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("""SELECT 1 FROM deliveries WHERE approval_key=?
                              OR (campaign_id=? AND recipient=?)""",
                          (key, campaign_id, recipient)).fetchone():
                raise DeliveryReplayError("recipient already attempted in this campaign")
            if self._used(db, now) >= daily_limit:
                raise GmailDeliveryError("daily sending safety limit reached")
            db.execute(
                "INSERT INTO deliveries(approval_key,campaign_id,recipient,status,attempted_at) "
                "VALUES(?,?,?,?,?)",
                (key, campaign_id, recipient, "dispatching", now.isoformat()),
            )

    def finish(self, key: str, status: str, *, now: datetime,
               message_id: str | None = None, detail: str | None = None) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE deliveries SET status=?,completed_at=?,gmail_message_id=?,detail=? "
                "WHERE approval_key=?",
                (status, now.isoformat(), message_id, (detail or "")[:500], key),
            )

    def capacity_used(self, now):
        with closing(self._connect()) as db:
            return self._used(db, now)

    def sent_in_last_24h(self, now: datetime) -> int:
        cutoff = (now - timedelta(hours=24)).isoformat()
        with closing(self._connect()) as db, db:
            return db.execute(
                "SELECT COUNT(*) FROM deliveries WHERE status='sent' AND completed_at>=?",
                (cutoff,),
            ).fetchone()[0]


def _refresh_access_token(config: GmailConfig) -> str:
    payload = urlencode({
        "client_id": config.client_id,
        "refresh_token": config.refresh_token,
        "grant_type": "refresh_token",
        **({"client_secret": config.client_secret} if config.client_secret else {}),
    }).encode()
    req = Request(TOKEN_URL, data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urlopen(req, context=google_context(), timeout=20) as response:
            data = json.loads(response.read().decode())
    except HTTPError as exc:
        # Never include response bodies: they can contain sensitive OAuth diagnostics.
        raise GmailDeliveryError(f"Google OAuth token refresh failed (HTTP {exc.code})") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise GmailDeliveryError("Google OAuth token refresh failed; no message was sent") from exc
    token = data.get("access_token")
    if not token:
        raise GmailDeliveryError("Google OAuth response did not contain an access token")
    return token


def _header_value(value: str, name: str) -> str:
    if not value or "\r" in value or "\n" in value:
        raise GmailDeliveryError(f"invalid {name} header")
    return value


def _send_one(config: GmailConfig, token: str, message: dict) -> str:
    from_name, from_email = parseaddr(message.get("sender_identity", ""))
    if normalize_email(from_email) != config.sender_email:
        raise GmailDeliveryError("approved sender identity does not match the connected Gmail account")
    if normalize_email(message.get("reply_to", "")) != config.reply_to:
        raise GmailDeliveryError("approved Reply-To does not match configured Reply-To")
    mail = EmailMessage()
    mail["To"] = normalize_email(message["recipient"])
    mail["From"] = f"{from_name} <{config.sender_email}>" if from_name else config.sender_email
    mail["Reply-To"] = config.reply_to
    mail["Subject"] = _header_value(message["subject"], "Subject")
    mail.set_content(message["body"])
    raw = base64.urlsafe_b64encode(mail.as_bytes()).decode().rstrip("=")
    req = Request(
        SEND_URL,
        data=json.dumps({"raw": raw}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, context=google_context(), timeout=30) as response:
            result = json.loads(response.read().decode())
    except HTTPError as exc:
        # A timeout or server-side failure can be ambiguous; caller records and blocks replay.
        raise GmailDeliveryError(f"Gmail API send failed (HTTP {exc.code}); inspect Sent before any manual retry") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise GmailDeliveryError("Gmail API result is uncertain; inspect Sent before any manual retry") from exc
    message_id = result.get("id")
    if not message_id:
        raise GmailDeliveryError("Gmail API returned no message ID; inspect Sent before any manual retry")
    return message_id


def _approved_messages(record: dict) -> tuple[str, list[dict]]:
    if not verify_approval(record):
        raise GmailDeliveryError("approval fingerprint is invalid or approval is not pending")
    if record.get("approval_type") == "individual":
        return record["message_sha256"], [record["message"]]
    if record.get("approval_type") == "batch":
        return record["batch_sha256"], list(record["messages"])
    raise GmailDeliveryError("unsupported approval type")


def validate_messages(messages, campaign_id, config):
    if not messages or len(messages) > config.per_run_limit:
        raise GmailDeliveryError("approval batch is empty or exceeds the configured per-run limit")
    # Preflight the complete batch before dispatching its first message.
    recipients = []
    for message in messages:
        if message.get("campaign_id") != campaign_id:
            raise GmailDeliveryError("campaign mismatch")
        _header_value(message["subject"], "Subject")
        recipient = normalize_email(message.get("recipient", ""))
        if normalize_email(message.get("reply_to", "")) != config.reply_to:
            raise GmailDeliveryError("approved Reply-To does not match configured Reply-To")
        _, from_email = parseaddr(message.get("sender_identity", ""))
        if normalize_email(from_email) != config.sender_email:
            raise GmailDeliveryError("approved sender identity does not match connected Gmail account")
        recipients.append(recipient)
    if len(set(recipients)) != len(recipients):
        raise GmailDeliveryError("duplicate recipients in approved batch")
    return recipients


def send_approved(record: dict, config: GmailConfig, suppression: SuppressionLedger,
                  ledger: DeliveryLedger | None = None, *, now: datetime | None = None,
                  sender=None, token_provider=None) -> dict:
    """Dispatch only an intact approved snapshot; recheck suppression immediately before each send."""
    now = now or datetime.now(timezone.utc)
    ledger = ledger or DeliveryLedger(config.database_path)
    approval_key, messages = _approved_messages(record)
    recipients = validate_messages(messages, record["campaign_id"], config)
    if ledger.capacity_used(now) + len(messages) > config.daily_limit:
        raise GmailDeliveryError("daily sending safety limit would be exceeded")
    # Obtain one access token for the run; no token or secret is written to the ledger.
    token = None
    sent, failures = [], []
    for index, (message, recipient) in enumerate(zip(messages, recipients)):
        try:
            if suppression.contains(recipient):
                raise GmailDeliveryError("recipient is now suppressed")
        except LedgerIntegrityError as exc:
            raise GmailDeliveryError("suppression ledger integrity failure; dispatch stopped") from exc
        key = (approval_key if len(messages) == 1
               else f"{approval_key}:{index}:{_message_digest(message)}")
        if token is None:
            token = (token_provider or _refresh_access_token)(config)
            if suppression.contains(recipient):
                raise GmailDeliveryError("recipient suppressed during authentication")
        ledger.claim(key, record["campaign_id"], recipient, now, config.daily_limit)
        try:
            message_id = (sender or _send_one)(config, token, message)
            ledger.finish(key, "sent", now=datetime.now(timezone.utc), message_id=message_id)
            sent.append({"recipient": recipient, "message_id": message_id})
        except Exception as exc:
            # A failure after claiming is not blindly retried; API acceptance may be ambiguous.
            ledger.finish(key, "outcome_unknown", now=datetime.now(timezone.utc),
                          detail=type(exc).__name__)
            failures.append({"recipient": recipient, "status": "outcome_unknown",
                             "error": type(exc).__name__})
            break
    return {
        "campaign_id": record["campaign_id"],
        "approval_type": record["approval_type"],
        "sent_count": len(sent),
        "failed_or_uncertain_count": len(failures),
        "sent": sent,
        "failures": failures,
        "status": "sent" if not failures and len(sent) == len(messages) else
                  "partially_sent" if sent else "not_sent_or_uncertain",
    }


def _message_digest(message: dict) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(message, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
