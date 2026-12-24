"""Local research intake. No network lookups, model calls or delivery actions."""
import csv
import io
import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from fastapi import HTTPException
from vm1.approval import LedgerIntegrityError, normalize_email

DOWNLOADS = Path.home() / "Downloads"
FILENAME = re.compile(r"prospects?[-_][a-z0-9_. -]+(?:\([0-9]+\))?\.(?:json|csv)", re.I)
DOMAIN = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")
SCHEMA = """CREATE TABLE IF NOT EXISTS prior_contacts(value TEXT PRIMARY KEY);"""


def check(ok, message):
    if not ok:
        raise HTTPException(422, message)


def normalize(value):
    check(isinstance(value,str), "Expected an address or domain.")
    text = value.strip().lower()
    if "@" in text:
        try:
            return normalize_email(text)
        except ValueError:
            raise HTTPException(422, "Invalid email in history.") from None
    domain = re.sub("^https?://","",text).split("/")[0].removeprefix("www.").rstrip(".")
    check(DOMAIN.fullmatch(domain), "Invalid domain in history.")
    return domain


def saved(db):
    return [r[0] for r in db.execute("SELECT value FROM prior_contacts ORDER BY value")]


def matches(domain,email,values):
    candidates = {domain.lower().rstrip("."), email.lower().rsplit("@", 1)[-1].rstrip(".")}
    return email.lower() in values or any(
        candidate == v or candidate.endswith("."+v) or v.endswith("."+candidate)
        for v in values if "@" not in v for candidate in candidates if candidate)


def add_history(db, values):
    check(isinstance(values,list) and 0<len(values)<=5000, "Choose 1–5,000 contacts.")
    unique = {normalize(v) for v in values}
    # Adding history must not race a batch that has already left the scheduler.
    rows = db.execute("""SELECT c.domain,c.email,d.status FROM companies c
        JOIN dispatch_member m ON c.domain=m.domain JOIN dispatch d ON d.id=m.job
        WHERE d.status IN ('scheduled','sending')""")
    for domain,email,status in rows:
        if matches(domain,email,unique):
            check(status!="sending", "A matching delivery is in progress. Inspect it before importing history.")
            check(False,"Cancel the scheduled batch for "+domain+" before importing this history.")
    before = db.total_changes
    db.executemany("INSERT OR IGNORE INTO prior_contacts VALUES(?)",[(v,) for v in unique])
    count = db.total_changes-before
    for domain,email in db.execute("SELECT domain,email FROM companies").fetchall():
        if matches(domain,email,unique):
            db.execute("""DELETE FROM outbox WHERE domain=? AND reported IS NULL
                AND domain NOT IN (SELECT domain FROM dispatch_member)""",(domain,))
            db.execute("""UPDATE companies SET stage='hold' WHERE domain=? AND stage!='rejected'
                AND domain NOT IN (SELECT domain FROM outbox)
                AND domain NOT IN (SELECT domain FROM dispatch_member)""",(domain,))
    return f"Saved {count} new history entries"


def sources(db,queue):
    known = set(saved(db))
    previous = set()
    suppressed = set()
    if queue:
        try:
            suppressed = {r["email"] for r in queue.suppression.entries()}
            with closing(queue.ledger._connect()) as ledger:
                previous = {r[0] for r in ledger.execute(
                    "SELECT recipient FROM deliveries UNION SELECT recipient FROM queue_members")}
        except (OSError, sqlite3.Error, LedgerIntegrityError, KeyError):
            raise HTTPException(422,"Could not check delivery history. Inspect the local ledger.") from None
    return known,previous,suppressed


def exclusions(db, queue):
    """Return discovery exclusions plus a separately attributable communication history.

    Workspace membership is useful for deduplication, but is not evidence that a
    company was contacted. Communication prompts must use communication_history,
    never the broader domains/emails fields.
    """
    values = set(saved(db))
    workspace = set()
    contacted = set(saved(db))
    opted_out = set()
    sent = 0
    for domain, email, reported in db.execute("""
        SELECT c.domain,c.email,o.reported FROM companies c
        LEFT JOIN outbox o ON c.domain=o.domain"""):
        workspace.update((domain, email.lower()))
        values.update((domain, email.lower()))
        if reported:
            contacted.update((domain, email.lower()))
            sent += 1
    ledger = False
    warning = None
    if queue:
        try:
            known, previous, suppressed = sources(db, queue)
            values.update(known | previous | suppressed)
            contacted.update(known | previous)
            opted_out.update(suppressed)
            ledger = True
        except HTTPException:
            warning = "Delivery history could not be read. Check the ledger before using the prompt."
    # Preserve the historical combined fields for discovery/verification deduplication.
    # Communication receives only actual prior-contact/opt-out evidence.
    return dict(
        domains=sorted(v for v in values if "@" not in v),
        emails=sorted(v for v in values if "@" in v),
        sent=sent,
        ledger=ledger,
        warning=warning,
        communication_history=dict(
            domains=sorted(v for v in contacted if "@" not in v),
            emails=sorted(v for v in contacted if "@" in v),
            opted_out_emails=sorted(opted_out),
        ),
        workspace_domains=sorted(v for v in workspace if "@" not in v),
        workspace_emails=sorted(v for v in workspace if "@" in v),
    )


def conflict(domain,email,index):
    known,previous,suppressed = index
    email=email.lower()
    if email in suppressed:
        return "Opted out"
    if email in previous:
        return "Already attempted or queued"
    if matches(domain,email,known):
        return "Prior contact"


def guard(db,queue,domain):
    row=db.execute("SELECT email FROM companies WHERE domain=?", (domain,)).fetchone()
    check(row,"Unknown prospect.")
    reason=conflict(domain,row[0],sources(db,queue))
    check(not reason, f"{domain} · {reason}")


def preview(db,queue,batch,validator):
    # Flag identical rows individually so the operator can import the first.
    errors = next((e for e in validator.iter_errors(batch)
                   if not (e.validator=="uniqueItems" and list(e.path)==["items"])), None)
    if errors:
        path=" / ".join(map(str,errors.absolute_path)) or "Batch"
        raise HTTPException(422,f"{path} · {errors.message[:180]}")
    check(batch["items"], "No prospects in this batch.")
    seen = set()
    for domain,email in db.execute("SELECT domain,email FROM companies"):
        seen.update((domain,email.lower()))
    existing = db.execute("SELECT 1 FROM batches WHERE id=?",(batch["batch_id"],)).fetchone()
    index=sources(db,queue)
    results=[]
    within=set()
    for p in batch["items"]:
        domain,email=p["domain"],p["contact"]["email"].lower()
        reason=conflict(domain,email,index)
        if not reason and p["stage"]=="review" and p["contact"]["route"]!="direct":
            reason="Approved prospects require a published direct contact"
        if not reason:
            if existing:
                reason="Batch ID already used"
            elif domain.startswith("www."):
                reason="Remove www. from the domain"
            elif matches(domain,email,seen):
                reason="Already in workspace"
            elif matches(domain,email,within):
                reason="Repeated in file"
        if not reason:
            within.update((domain,email))
        results.append(dict(domain=domain,email=email,reason=reason))
    return dict(batch=batch,rows=results,ledger=bool(queue))


def downloads():
    try:
        files=[p for p in DOWNLOADS.iterdir() if FILENAME.fullmatch(p.name)
               and not p.is_symlink() and p.is_file()]
        return [p.name for p in sorted(files,key=lambda f:f.stat().st_mtime,reverse=True)[:30]]
    except OSError:
        raise HTTPException(422,"Downloads unavailable. Use Choose file instead.") from None


def read_download(name):
    check(isinstance(name,str) and FILENAME.fullmatch(name),"Choose a prospects JSON or CSV file.")
    try:
        fd=os.open(DOWNLOADS/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as file:
            check(stat.S_ISREG(os.fstat(fd).st_mode),"Choose a regular file.")
            raw=file.read(2000001)
        check(len(raw)<=2000000,"Batch exceeds 2 MB.")
        return parse_csv(raw.decode("utf-8-sig")) if name.lower().endswith(".csv") else json.loads(raw)
    except (OSError,ValueError,RecursionError):
        raise HTTPException(422,"Cannot read this batch. Check its JSON or CSV or choose another file.") from None


def parse_csv(raw):
    """Convert the shared flat CSV contract to the existing batch schema."""
    check(isinstance(raw, str), "Choose a CSV text file.")
    check(len(raw.encode("utf-8")) <= 2000000, "Batch exceeds 2 MB.")
    columns = json.loads((Path(__file__).resolve().parent / "src/research-csv-columns.json").read_text())
    try:
        reader = csv.reader(io.StringIO(raw.removeprefix("\ufeff"), newline=""), strict=True)
        check(next(reader, None) == columns, "CSV header does not match the verification prompt.")
        batch = None
        for number, values in enumerate(reader, 1):
            check(number <= 50, "Maximum 50 prospects per batch.")
            check(len(values) == len(columns), f"CSV record {number}: incorrect column count.")
            row = dict(zip(columns, values))
            metadata = {key: row.pop(key) for key in columns[:5]}
            if batch is None:
                batch = dict(metadata, items=[])
            check(all(batch[key] == value for key, value in metadata.items()), "CSV batch metadata must match on every row.")
            check(row["contact.route"] in ("direct", "shared"), "Contact route must be direct or a published shared inbox.")
            check(row["stage"] in ("review", "hold"), "Invalid research stage.")
            row["stage"] = "review"
            item = {}
            for key, value in row.items():
                if key == "priority_reason" and not value.strip():
                    continue
                if "." in key:
                    group, field = key.split(".", 1)
                    item.setdefault(group, {})[field] = value
                else:
                    item[key] = value
            batch["items"].append(item)
        check(batch is not None, "No approved prospects in this CSV.")
        return batch
    except (csv.Error, UnicodeError):
        raise HTTPException(422, "Malformed CSV. Export UTF-8 with quoted multiline fields.") from None
