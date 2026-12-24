"""Durable local dispatch. Only explicitly confirmed jobs enter this table."""
import json
import socket
import ssl
import logging
from urllib.error import HTTPError, URLError
import os
import re
import sys
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import HTTPException

PILOT = Path(__file__).resolve().parents[1] / "pilot"
sys.path.insert(0, str(PILOT))
from vm1.approval import approve_campaign, normalize_email, LedgerIntegrityError
from vm1.delivery_queue import Queue, digest, utc
from vm1.gmail_delivery import GmailConfig, GmailDeliveryError, send_approved, validate_messages

CAMPAIGN = "prospectr-first-contact-v1"
CHECKS = ("email_verified", "contact_route_confirmed", "jurisdiction_cleared",
          "recipient_type_cleared", "history_checked")
FOOTER = '\n\nIf you prefer no further emails, reply "unsubscribe".'
SCHEMA = """
CREATE TABLE IF NOT EXISTS dispatch(
    id TEXT PRIMARY KEY, due TEXT NOT NULL, record TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dispatch_member(
    domain TEXT PRIMARY KEY REFERENCES companies(domain), job TEXT REFERENCES dispatch(id),
    outcome TEXT NOT NULL, message_id TEXT);
"""


def now():
    return datetime.now(timezone.utc)


def need(condition, message):
    if not condition:
        raise HTTPException(422, message)


def configure(setup=False):
    data = Path(os.getenv("PROSPECTR_PILOT", PILOT)).expanduser().resolve()
    env = data / ".env"
    if env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("GMAIL_") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key, value)
    config = GmailConfig.from_env()
    # ProspectR keeps its documented conservative ceiling even when the shared
    # pilot environment contains larger campaign limits.
    daily_limit = min(config.daily_limit, 10)
    config = replace(config, daily_limit=daily_limit,
                     per_run_limit=min(config.per_run_limit, 5, daily_limit))
    if not config.client_secret and setup and re.fullmatch(r"[A-Za-z0-9_.-]+",config.client_id):
        path = Path.home() / "Downloads" / ("client_secret_"+config.client_id+".json")
        if path.is_file() and input("Use the matching Desktop OAuth file in Downloads for this session? Type YES: ")=="YES":
            installed = json.loads(path.read_text()).get("installed",{})
            if installed.get("client_id")==config.client_id:
                config = replace(config,client_secret=installed.get("client_secret"))
    if not config.client_secret:
        raise GmailDeliveryError("Missing GMAIL_CLIENT_SECRET. Run the Desktop OAuth sync helper.")
    if config.sender_email != "denzelshato.business@gmail.com":
        raise GmailDeliveryError("Check GMAIL_SENDER_EMAIL.")
    config = replace(config, database_path=str((data / config.database_path).resolve()))
    path = Path(config.database_path)
    suppression = path.with_name("suppression.jsonl")
    if setup and not path.exists() and not suppression.exists():
        print("No Gmail ledger found at", path)
        if input("Only for a first setup with no prior ledger or opt-outs to restore, type NEW: ")=="NEW":
            queue = Queue(config)
            suppression.touch(mode=0o600,exist_ok=False)
            return queue
    if not path.is_file() or not suppression.is_file():
        raise GmailDeliveryError("Delivery database missing. Restore it or initialize a new pilot ledger.")
    import sqlite3
    with closing(sqlite3.connect(path)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='deliveries'").fetchone():
            raise GmailDeliveryError("Unrecognized delivery ledger. Restore the correct database.")
    queue = Queue(config)
    queue.suppression.entries()
    return queue


def info(q, db=None):
    if not q:
        return None
    c = q.config
    test = owner_result(q)
    remaining = max(0, c.daily_limit-q.ledger.capacity_used(now()))
    reserved = 0 if db is None else db.execute("""SELECT count(*) FROM dispatch_member m
        JOIN dispatch d ON d.id=m.job WHERE d.status IN ('scheduled','sending')
        AND d.due<=?""",(utc((now()+timedelta(hours=24)).isoformat()),)).fetchone()[0]
    return dict(sender=f"Denzel Shato <{c.sender_email}>", reply=c.reply_to,
                testDetail=test["detail"], retryTest=test["retry"], apiRecovery=test["apiRecovery"],
                limit=c.per_run_limit, daily=c.daily_limit, ownerTest=test["status"],
                remaining=remaining, readyRemaining=max(0, remaining-reserved), footer=FOOTER)


def guard(db, domain):
    need(not db.execute("SELECT 1 FROM dispatch_member WHERE domain=?", (domain,)).fetchone(),
         "Delivery locked. Cancel the scheduled batch before changing a draft.")


def history(q, messages):
    with closing(q.ledger._connect()) as db:
        for message in messages:
            email = message["recipient"]
            need(not db.execute("""SELECT 1 FROM deliveries WHERE recipient=?
                UNION ALL SELECT 1 FROM queue_members WHERE recipient=?""",(email,email)).fetchone(),
                "Address already queued or attempted in the pilot ledger.")



def send_shortlisted(db, a, q):
    """Approve exact shortlisted drafts and queue them atomically, in one confirmed action."""
    need(q is not None, "Start the local app with --enable-delivery.")
    need(a.get("confirm") is True and a.get("checks_confirmed") is True,
         "Confirm the messages and recipient checks before sending.")
    cfg = info(q, db)
    rows = a.get("items")
    need(isinstance(rows,list) and 1<=len(rows)<=cfg["readyRemaining"],
         "Selection exceeds the available sending capacity. Refresh and select fewer prospects.")
    domains = []
    items = []
    for entry in rows:
        need(isinstance(entry,dict) and isinstance(entry.get("domain"),str), "Invalid recipient.")
        domain = entry["domain"]
        need(domain not in domains, "Duplicate recipient.")
        domains.append(domain)
        guard(db,domain)
        row = db.execute("""SELECT c.stage,o.reported FROM companies c
            LEFT JOIN outbox o ON o.domain=c.domain WHERE c.domain=?""",(domain,)).fetchone()
        need(row and row[0]=="shortlist" and not row[1], "Only unsent shortlisted drafts can be sent.")
        db.execute("INSERT OR IGNORE INTO outbox VALUES(?,?,NULL)",(domain,now().isoformat()))
        items.append(dict(domain=domain,message=entry.get("message"),checks=dict.fromkeys(CHECKS,True),
                          source="Operator confirmed published address and recorded contact source"))
    # The original delivery path checks the exact message, suppression, ledger and signed
    # approval. All chunks are written in the same workspace transaction or rolled back.
    for start in range(0,len(items),cfg["limit"]):
        action(db,dict(kind="schedule",items=items[start:start+cfg["limit"]],due="now",confirm=True),q)
    return "Confirmed Gmail send · "+", ".join(domains)


def action(db, a, q):
    kind = a["kind"]
    if kind == "send_shortlisted":
        return send_shortlisted(db,a,q)
    if kind == "cancel_delivery":
        job = a.get("job")
        need(isinstance(job,str) and db.execute(
            "UPDATE dispatch SET status='cancelled' WHERE id=? AND status IN ('scheduled','blocked')",
            (job,)).rowcount, "Only pending or blocked batches can be cancelled.")
        db.execute("DELETE FROM dispatch_member WHERE job=?", (job,))
        return "Cancelled delivery · "+job[:8]
    need(q is not None, "Start the local app with --enable-delivery.")
    if kind == "suppress":
        need(isinstance(a.get("email"),str), "Enter an email address.")
        address = normalize_email(a["email"])
        if not q.suppression.contains(address):
            q.suppression.add(address, reason="opt_out", source="ProspectR", recorded_at=now().isoformat())
        return "Opt-out recorded · "+address
    cfg = info(q)
    at = now()
    need(a.get("confirm") is True, "Confirm delivery explicitly.")
    due = a.get("due")
    need(isinstance(due,str), "Specify a delivery time.")
    due = utc(at.isoformat() if due=="now" else due)
    need(datetime.fromisoformat(due)>=at, "Select a future time.")
    rows = a.get("items")
    need(isinstance(rows,list) and 1<=len(rows)<=cfg["limit"], "Check the batch size.")
    items = []
    for item in rows:
        need(isinstance(item,dict) and isinstance(item.get("domain"),str), "Invalid recipient.")
        domain = item["domain"]
        guard(db, domain)
        row = db.execute("""SELECT c.draft,b.original FROM companies c JOIN batches b ON c.batch=b.id
            JOIN outbox o ON o.domain=c.domain WHERE c.domain=? AND c.stage='shortlist'
            AND o.reported IS NULL""", (domain,)).fetchone()
        need(row, "Every draft needs current approval.")
        p = next(x for x in json.loads(row[1])["items"] if x["domain"]==domain)
        draft = json.loads(row[0]) if row[0] else p["draft"]
        email = normalize_email(p["contact"]["email"])
        body = re.sub(r"^[ \t]*If you[’\x27]d prefer no further emails from me, just let me know\.[ \t]*(?:\r?\n|$)", "", draft["body"], flags=re.I | re.M).rstrip()
        if not re.search(r"unsubscribe|opt[- ]out|stop receiving",body,re.I):
            body += FOOTER
        expected = dict(domain=domain, recipient=email, subject=draft["subject"], body=body,
                        sender_identity=cfg["sender"],reply_to=cfg["reply"])
        need(item.get("message")==expected, "Message or sender changed. Review again.")
        checks = item.get("checks")
        need(isinstance(checks,dict) and all(checks.get(k) is True for k in CHECKS),
             "Complete each recipient check.")
        source = item.get("source")
        need(isinstance(source,str) and 3<=len(source.strip())<=500, "Enter how the address was verified.")
        inbox = dict(email=email, status="published_unverified", source_url=p["contact"]["email_url"])
        items.append(dict(prospect=dict(domain=domain,contact_intelligence=dict(public_business_inboxes=[inbox])),
                          labels=dict(**{k:checks[k] for k in CHECKS},verified_email=email,email_verification_source=source),
                          subject=draft["subject"],body=body,sender_identity=cfg["sender"],reply_to=cfg["reply"]))
    record = approve_campaign(mode="individual" if len(items)==1 else "batch",campaign_id=CAMPAIGN,
                              items=items,suppression=q.suppression,approved_by="Denzel Shato",approved_at=at.isoformat())
    messages = record.get("messages") or [record["message"]]
    validate_messages(messages,CAMPAIGN,q.config)
    history(q,messages)
    job = digest([str(q.ledger.path.resolve()),due,record])
    db.execute("INSERT INTO dispatch VALUES(?,?,?,'scheduled')",(job,due,json.dumps(record)))
    db.executemany("INSERT INTO dispatch_member VALUES(?,?,'scheduled',NULL)",[(m["domain"],job) for m in messages])
    return "Scheduled Gmail · "+", ".join(m["recipient"] for m in messages)


def event(db, label, job):
    db.execute("INSERT INTO activity(label,time,action) VALUES(?,?,?)",
               (label,now().isoformat(),json.dumps(dict(kind="dispatch",job=job))))


def tick(connect, q, **transport):
    """Claim once before network I/O. A crash leaves a locked job for inspection."""
    at = now()
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT id,due,record FROM dispatch WHERE status='scheduled'
            AND due<=? ORDER BY due LIMIT 1""",(utc(at.isoformat()),)).fetchone()
        if not row:
            return False
        job,due,raw = row
        # Recheck historical contacts while holding the same write lock used to
        # claim the dispatch. History imports cannot race a claimed job.
        import research
        known = set(research.saved(db))
        recipients = db.execute("""SELECT c.domain,c.email FROM companies c
            JOIN dispatch_member m ON c.domain=m.domain WHERE m.job=?""",(job,)).fetchall()
        # Invalid signed records must reach the existing locked hold path,
        # not crash the scheduler before it claims the job.
        messages = []
        try:
            record = json.loads(raw)
            if digest([str(q.ledger.path.resolve()),due,record]) == job:
                messages = record.get("messages") or [record["message"]]
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
        if any(research.matches(domain,email,known) for domain,email in recipients) or any(
                research.matches(m["domain"],m["recipient"],known) for m in messages):
            db.execute("UPDATE dispatch SET status='blocked' WHERE id=?", (job,))
            db.execute("UPDATE dispatch_member SET outcome='blocked' WHERE job=?", (job,))
            event(db,"Gmail blocked · historical contact · "+job[:8],job)
            return True
        db.execute("UPDATE dispatch SET status='sending' WHERE id=?", (job,))
        event(db,"Gmail dispatch started · "+job[:8],job)
    status, reason = "hold", "Inspect Gmail Sent and the delivery ledger. No retry."
    try:
        record = json.loads(raw)
        if digest([str(q.ledger.path.resolve()),due,record])!=job or record["campaign_id"]!=CAMPAIGN:
            raise RuntimeError()
        messages = record.get("messages") or [record["message"]]
        history(q,messages)
        if any(q.suppression.contains(m["recipient"]) for m in messages):
            raise GmailDeliveryError("suppressed batch member")
        if at-datetime.fromisoformat(due)>timedelta(minutes=15):
            raise ValueError("Missed window")
        result = send_approved(record,q.config,q.suppression,q.ledger,now=at,**transport)
        status = "sent" if result["status"]=="sent" else "hold"
    except HTTPException:
        reason = "Prior delivery found. Check the pilot ledger."
    except (GmailDeliveryError,LedgerIntegrityError,ValueError) as exc:
        msg = str(exc).lower()
        reason = ("Missed the 15-minute window" if "missed window" in msg else
                  "Check opt-outs and the suppression ledger" if "suppress" in msg else
                  "Check Gmail authentication" if "oauth" in msg else
                  "Sending limit reached" if "limit" in msg else "Preflight failed. Check Gmail settings")
        status = "blocked"
    except Exception:
        pass
    with closing(connect()) as db, db, closing(q.ledger._connect()) as ledger:
        db.execute("BEGIN IMMEDIATE")
        recipients = db.execute("""SELECT c.domain,c.email FROM companies c JOIN dispatch_member m
            ON c.domain=m.domain WHERE m.job=?""",(job,)).fetchall()
        outcomes = []
        for domain,email in recipients:
            attempt = ledger.execute("""SELECT status,gmail_message_id,completed_at FROM deliveries
                WHERE campaign_id=? AND recipient=?""",(CAMPAIGN,normalize_email(email))).fetchone()
            if attempt and status=="blocked":
                status = "hold"
            outcomes.append((domain,attempt))
        if status=="sent" and not all(a and a[0]=="sent" for _,a in outcomes):
            status = "hold"
        db.execute("UPDATE dispatch SET status=? WHERE id=?",(status,job))
        for domain,attempt in outcomes:
            outcome = attempt[0] if attempt else ("blocked" if status=="blocked" else "not attempted")
            if outcome=="sent":
                db.execute("UPDATE outbox SET reported=? WHERE domain=?", (attempt[2],domain))
            db.execute("UPDATE dispatch_member SET outcome=?,message_id=? WHERE domain=?",
                       (outcome,attempt[1] if attempt else None,domain))
            event(db,"Gmail · "+domain+" · "+outcome+("" if outcome=="sent" else " · "+reason),job)
    return True


SELF_TEST = "prospectr-owner-check-v1"
OWNER = "denzelshato.business@gmail.com"


def owner_result(q):
    with closing(q.ledger._connect()) as db:
        row = db.execute("""SELECT approval_key,status,detail FROM deliveries
            WHERE approval_key IN (?,?) OR approval_key GLOB ? ORDER BY rowid DESC LIMIT 1""",
            (SELF_TEST, SELF_TEST+"-recovery", SELF_TEST+"-api-*")).fetchone()
    if not row:
        return dict(status=None,detail=None,retry=False,apiRecovery=None)
    key,status,detail = row
    # Bind confirmation to the previous rejection. A stale tab cannot trigger another attempt.
    rejected = (status in ("outcome_unknown","rejected") and
                detail=="Gmail HTTP 403. Enable the Gmail API in the OAuth project.")
    return dict(status=status,detail=detail,apiRecovery=digest(key) if rejected else None,
                retry=bool(rejected or (key==SELF_TEST and status=="outcome_unknown")))


def test_status(q):
    return owner_result(q)["status"]


def failure_detail(exc):
    """Only fixed descriptions and status codes may reach logs, storage or the UI."""
    cause = exc.__cause__ or exc
    if isinstance(cause, HTTPError):
        hint = {
            400:"Gmail rejected the request format.",
            401:"Check the connected Google account and authorization.",
            403:"Check Gmail API access and send permission.",
            429:"Gmail rate limit reached.",
        }.get(cause.code, "Check Gmail Sent before any further action.")
        known = {
            "accessNotConfigured":"Enable the Gmail API in the OAuth project.",
            "SERVICE_DISABLED":"Enable the Gmail API in the OAuth project.",
            "insufficientPermissions":"Reconnect Google with Gmail send permission.",
            "ACCESS_TOKEN_SCOPE_INSUFFICIENT":"Reconnect Google with Gmail send permission.",
            "dailyLimitExceeded":"Google daily limit reached.",
            "userRateLimitExceeded":"Google account rate limit reached.",
            "rateLimitExceeded":"Google rate limit reached.",
            "domainPolicy":"Google account policy blocks this request.",
            "failedPrecondition":"Check that Gmail is available for this account.",
        }
        try:
            error = json.loads(cause.read(32768)).get("error", {})
            for item in error.get("details", []) + error.get("errors", []):
                if item.get("reason") in known:
                    hint = known[item["reason"]]
                    break
        except Exception:
            pass
        return f"Gmail HTTP {cause.code}. {hint}"
    if isinstance(cause, URLError):
        cause = cause.reason
    if isinstance(cause, socket.gaierror):
        return "DNS lookup failed for gmail.googleapis.com. Check your connection."
    if isinstance(cause, ssl.SSLCertVerificationError):
        return "Certificate verification failed for Gmail. Check the Mac clock and certificate settings."
    if isinstance(cause, ssl.SSLError):
        return "TLS connection to Gmail failed."
    if isinstance(cause, TimeoutError):
        return "Gmail timed out. Acceptance is uncertain."
    if isinstance(cause, OSError):
        return "Network connection to Gmail failed."
    if isinstance(cause, (ValueError, GmailDeliveryError)):
        return "Gmail request or response validation failed. No message ID confirmed."
    return "Local Gmail sender failed. No message ID confirmed."


def owner_check(q, confirmation):
    """Explicit owner test. Only confirmed API rejections reopen recovery. No prospect, draft or workspace changes."""
    from vm1.gmail_delivery import _refresh_access_token, _send_one
    need(q is not None and q.config.sender_email == OWNER, "Gmail delivery unavailable.")
    prior = owner_result(q)
    key = SELF_TEST
    if prior["apiRecovery"]:
        need(confirmation == {"confirm": OWNER, "checkedSentAndMissing": True,
                              "enabledAfter": prior["apiRecovery"]},
             "Enable the Gmail API, check Sent, and confirm a fresh test.")
        key += "-api-" + prior["apiRecovery"]
    elif prior["retry"]:
        need(confirmation == {"confirm": OWNER,"checkedSentAndMissing": True},
             "Check Gmail Sent and explicitly confirm the recovery test.")
        key += "-recovery"
    else:
        need(confirmation == {"confirm": OWNER}, "Confirm the owner address only.")
        need(not prior["status"], "Test already attempted. Check Gmail Sent.")
    msg = dict(sender_identity=f"Denzel Shato <{OWNER}>", recipient=OWNER,
               reply_to=q.config.reply_to, subject="ProspectR delivery test",
               body="This is your ProspectR email delivery check. No prospects were contacted.")
    try:
        need(not q.suppression.contains(OWNER), "Owner address is suppressed.")
        token = _refresh_access_token(q.config)
        need(not q.suppression.contains(OWNER), "Owner address is suppressed.")
        q.ledger.claim(key, key, OWNER, now(), q.config.daily_limit)
    except GmailDeliveryError as exc:
        raise HTTPException(422, str(exc)) from None
    except (LedgerIntegrityError, OSError):
        raise HTTPException(422, "Check the suppression ledger. No test sent.") from None
    try:
        message_id = _send_one(q.config, token, msg)
    except Exception as exc:
        detail = failure_detail(exc)
        status = "rejected" if detail=="Gmail HTTP 403. Enable the Gmail API in the OAuth project." else "outcome_unknown"
        q.ledger.finish(key, status, now=now(), detail=detail)
        logging.warning("ProspectR owner test: %s", detail)
        raise HTTPException(502, detail) from None
    q.ledger.finish(key, "sent", now=now(), message_id=message_id)
    return {"status": "sent"}
