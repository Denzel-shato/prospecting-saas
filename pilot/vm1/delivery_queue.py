"""Local, explicitly triggered Gmail queue. Run from pilot with python -m vm1.delivery_queue."""
import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .approval import LedgerIntegrityError, SuppressionLedger, approve_campaign
from .gmail_delivery import DeliveryLedger, GmailConfig, GmailDeliveryError, send_approved, validate_messages


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("include a timezone in due_at")
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


class RequiredSuppression(SuppressionLedger):
    def entries(self):
        if not self.path.is_file():
            raise LedgerIntegrityError("missing suppression file, restore before proceeding")
        return super().entries()


class Queue:
    def __init__(self, config):
        self.config = config
        self.ledger = DeliveryLedger(config.database_path)
        self.suppression = RequiredSuppression(self.ledger.path.with_name("suppression.jsonl"))
        with closing(self.ledger._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS scheduled (
                id TEXT PRIMARY KEY, due TEXT NOT NULL, snapshot TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued')""")
            db.execute("""CREATE TABLE IF NOT EXISTS queue_members (
                campaign TEXT, recipient TEXT, job TEXT,
                PRIMARY KEY(campaign,recipient))""")

    def review(self, draft):
        record = approve_campaign(mode=draft["mode"], campaign_id=draft["campaign_id"],
                                  items=draft["items"], suppression=self.suppression,
                                  approved_by="preview", approved_at="preview")
        messages = record.get("messages") or [record.get("message")]
        validate_messages(messages, draft["campaign_id"], self.config)
        return {"due": utc(draft["due_at"]), "review_hash": digest(draft),
                "mode": draft["mode"], "messages": messages}

    def approve(self, draft, review_hash, owner):
        review = self.review(draft)
        if review_hash != review["review_hash"]:
            raise ValueError("draft or schedule changed, review again")
        record = approve_campaign(mode=draft["mode"], campaign_id=draft["campaign_id"],
                                  items=draft["items"], suppression=self.suppression,
                                  approved_by=owner, approved_at=datetime.now(timezone.utc).isoformat())
        due = review["due"]
        job = digest([due, record])
        with closing(self.ledger._connect()) as db, db:
            db.execute("INSERT INTO scheduled(id,due,snapshot) VALUES(?,?,?)",
                       (job, due, json.dumps(record)))
            for message in review["messages"]:
                pair = (record["campaign_id"], message["recipient"])
                if db.execute("SELECT 1 FROM deliveries WHERE campaign_id=? AND recipient=?", pair).fetchone():
                    raise ValueError("campaign recipient already attempted")
                db.execute("INSERT INTO queue_members VALUES(?,?,?)", (*pair, job))
        return {"id": job, "status": "queued", "due": due}

    def listing(self):
        with closing(self.ledger._connect()) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("""
                SELECT s.id,s.due,s.status,m.campaign,m.recipient,d.status AS outcome,d.gmail_message_id
                FROM scheduled s LEFT JOIN queue_members m ON s.id=m.job
                LEFT JOIN deliveries d ON m.campaign=d.campaign_id AND m.recipient=d.recipient
                ORDER BY s.due,s.id,m.recipient""")]

    def cancel(self, job):
        with closing(self.ledger._connect()) as db, db:
            if not db.execute("UPDATE scheduled SET status='cancelled' WHERE id=? AND status='queued'",
                              (job,)).rowcount:
                raise ValueError("only queued jobs can be cancelled")
            db.execute("DELETE FROM queue_members WHERE job=?", (job,))
        return {"status": "cancelled"}

    def run(self, job, *, live=False, now=None, **transport):
        now = now or datetime.now(timezone.utc)
        with closing(self.ledger._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT due,snapshot FROM scheduled WHERE id=? AND status='queued'",
                             (job,)).fetchone()
            if not row:
                raise ValueError("job missing or no longer queued")
            due, raw = row
            record = json.loads(raw)
            if digest([due, record]) != job:
                raise ValueError("queue snapshot changed")
            messages = record.get("messages") or [record.get("message")]
            validate_messages(messages, record["campaign_id"], self.config)
            if any(self.suppression.contains(m["recipient"]) for m in messages):
                raise ValueError("suppressed recipient, cancel and review batch")
            remaining = self.config.daily_limit - self.ledger._used(db, now)
            ready = due <= utc(now.isoformat()) and len(messages) <= min(remaining, self.config.per_run_limit)
            if not live:
                return {"preview": True, "due": due, "time_and_limits_ok": ready,
                        "remaining": remaining, "messages": messages}
            if not ready:
                raise ValueError("not due or insufficient sending capacity")
            db.execute("UPDATE scheduled SET status='running' WHERE id=?", (job,))
        # Commit before touching the network. A crashed worker leaves a visible hold.
        status = "needs_review"
        try:
            result = send_approved(record, self.config, self.suppression, self.ledger, now=now, **transport)
            status = result["status"]
            return result
        finally:
            with closing(self.ledger._connect()) as db, db:
                if status == "needs_review" and not db.execute("""
                    SELECT 1 FROM deliveries d JOIN queue_members m
                    ON d.campaign_id=m.campaign AND d.recipient=m.recipient WHERE m.job=?""",
                    (job,)).fetchone():
                    status = "queued"
                db.execute("UPDATE scheduled SET status=? WHERE id=?", (status, job))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "init", "review", "approve", "cancel", "run", "suppress"):
        sub = commands.add_parser(action, allow_abbrev=False)
        if action in ("review", "approve"):
            sub.add_argument("file", type=Path)
        if action == "approve":
            sub.add_argument("--review-hash", required=True)
            sub.add_argument("--by", required=True)
        if action in ("cancel", "run"):
            sub.add_argument("id")
        if action == "run":
            sub.add_argument("--send-approved", action="store_true")
        if action == "suppress":
            sub.add_argument("address")
            sub.add_argument("--reason", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    env = root / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("GMAIL_") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key, value)
    queue = Queue(GmailConfig.from_env())
    if args.action == "init":
        with closing(queue.ledger._connect()) as db:
            if any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                   for table in ("scheduled", "deliveries")):
                raise ValueError("existing history, restore your suppression file")
        queue.suppression.path.touch(mode=0o600, exist_ok=False)
        result = {"created": str(queue.suppression.path)}
    elif args.action == "list":
        result = queue.listing()
    elif args.action == "suppress":
        result = queue.suppression.add(args.address, reason=args.reason, source="operator",
                                       recorded_at=datetime.now(timezone.utc).isoformat())
    elif args.action == "cancel":
        result = queue.cancel(args.id)
    elif args.action == "run":
        result = queue.run(args.id, live=args.send_approved)
    else:
        draft = json.loads(args.file.read_text(encoding="utf-8"))
        result = (queue.review(draft) if args.action == "review"
                  else queue.approve(draft, args.review_hash, args.by))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except sqlite3.IntegrityError:
        raise SystemExit("Duplicate campaign recipient. Nothing added.")
    except (ValueError, KeyError, OSError, LedgerIntegrityError, GmailDeliveryError) as exc:
        raise SystemExit(str(exc))
