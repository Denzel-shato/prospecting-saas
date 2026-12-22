"""Optional local Gmail reader. No outbound mail or changes to the send grant."""
import base64
import hashlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import HTTPException
from vm1.google_tls import google_context

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
ROOT = "https://gmail.googleapis.com/gmail/v1/users/me/"
CALLBACK = "http://127.0.0.1:8765/api/mail/callback"
TOKEN = "https://oauth2.googleapis.com/token"
STAGES = ("Contacted","Interested","Meeting","Proposal","Won","Closed")
LOCK = threading.Lock()
PENDING = {}
SCHEMA = """
CREATE TABLE IF NOT EXISTS threads(
 domain TEXT PRIMARY KEY REFERENCES companies(domain), stage TEXT NOT NULL DEFAULT 'Contacted',
 paused INTEGER NOT NULL DEFAULT 0, draft TEXT NOT NULL DEFAULT '', thread_id TEXT, original_id TEXT);
CREATE TABLE IF NOT EXISTS replies(
 id TEXT PRIMARY KEY,domain TEXT NOT NULL REFERENCES companies(domain),stamp INTEGER NOT NULL,
 kind TEXT NOT NULL,subject TEXT NOT NULL,body TEXT NOT NULL,thread_id TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS replies_domain ON replies(domain,stamp);
CREATE TABLE IF NOT EXISTS followups(
 domain TEXT PRIMARY KEY REFERENCES companies(domain), reminder INTEGER NOT NULL, completed INTEGER);
CREATE TABLE IF NOT EXISTS mailbox(id INTEGER PRIMARY KEY CHECK(id=1),checked INTEGER,error TEXT);
"""


def token_path(db):
    return Path(db).with_suffix(".reader.json")


def require(value, message):
    if not value:
        raise HTTPException(422,message)


def start(queue):
    require(queue, "Start ProspectR with the configured Gmail account.")
    state, verifier = secrets.token_urlsafe(24),secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    PENDING.clear()
    PENDING[state] = (time.monotonic()+300,verifier)
    return {"url":"https://accounts.google.com/o/oauth2/v2/auth?"+urlencode(dict(
        client_id=queue.config.client_id,redirect_uri=CALLBACK,response_type="code",
        scope=SCOPE,access_type="offline",prompt="consent",login_hint=queue.config.sender_email,
        state=state,code_challenge=challenge,code_challenge_method="S256"))}


def request(url,token=None,data=None):
    req = Request(url,data=urlencode(data).encode() if data else None,
                  headers={"Authorization":"Bearer "+token} if token else {})
    with urlopen(req,context=google_context(),timeout=20) as response:
        return json.load(response)


def mailbox_identity(address):
    address = address.strip().lower()
    local, sep, domain = address.rpartition("@")
    if sep and domain == "gmail.com":
        return local.replace(".", "") + "@gmail.com"
    return address


def authorize(queue,path,state,code):
    expires, verifier = PENDING.pop(state,(0,None))
    require(queue and code and expires>time.monotonic(), "Consent expired or cancelled.")
    c=queue.config
    result=request(TOKEN,data=dict(client_id=c.client_id,client_secret=c.client_secret,code=code,
        code_verifier=verifier,redirect_uri=CALLBACK,grant_type="authorization_code"))
    require(SCOPE in result.get("scope","").split() and result.get("refresh_token"),
            "Read-only permission missing. Try connecting again.")
    profile=request(ROOT+"profile",result["access_token"])
    google_account = profile.get("emailAddress", "").strip().lower()
    configured_account = c.sender_email.strip().lower()
    if not google_account or mailbox_identity(google_account) != mailbox_identity(configured_account):
        raise HTTPException(422, "Google authorized " + (google_account or "an account with no email address") + "; ProspectR expects " + configured_account + ". Select the expected account or verify the Gmail sender configuration.")
    with LOCK:
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as f:
            json.dump(dict(account=c.sender_email,client=c.client_id,refresh=result["refresh_token"]),f)
        os.replace(f.name,path)


def disconnect(path):
    PENDING.clear()
    with LOCK:
        path.unlink(missing_ok=True)


def access(q,path):
    c=q.config
    saved=json.loads(path.read_text())
    require(saved["account"]==c.sender_email and saved["client"]==c.client_id,"Reconnect this mailbox.")
    result=request(TOKEN,data=dict(client_id=c.client_id,client_secret=c.client_secret,
        refresh_token=saved["refresh"],grant_type="refresh_token"))
    return result["access_token"]


def tracked(db):
    data={}
    for domain,email,reported,draft,batch,mid,tid,ref,record in db.execute("""
        SELECT c.domain,c.email,o.reported,c.draft,b.original,m.message_id,t.thread_id,t.original_id,d.record
        FROM companies c JOIN batches b ON b.id=c.batch JOIN outbox o ON o.domain=c.domain
        LEFT JOIN dispatch_member m ON m.domain=c.domain LEFT JOIN dispatch d ON d.id=m.job
        LEFT JOIN threads t ON t.domain=c.domain WHERE o.reported IS NOT NULL"""):
        orig=next(i for i in json.loads(batch)["items"] if i["domain"]==domain)
        sent=json.loads(draft) if draft else orig["draft"]
        if mid and record:
            signed=json.loads(record)
            sent=next(m for m in (signed.get("messages") or [signed["message"]]) if m["domain"]==domain)
        data[email.lower()]=dict(domain=domain,stamp=int(datetime.fromisoformat(reported).timestamp()*1000),
            mid=mid,thread=tid,ref=ref,subject=sent["subject"],body=sent["body"])
    return data


def subject(value):
    return re.sub(r"^(?:(?:re|fw|fwd):\s*)+","",value.strip().lower())


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden=0
        self.parts=[]

    def handle_starttag(self, tag, attrs):
        if tag in ("style","script","head"):
            self.hidden+=1
        elif tag in ("div","br","p","li"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style","script","head"):
            self.hidden=max(0,self.hidden-1)

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)


def opt_out(body):
    # Only inspect the new reply, not quoted outreach or signatures.
    lines = []
    for line in body.splitlines():
        if re.match(r"^\s*(?:>|On .+ wrote:|From:|-----Original Message-----|--\s*$)", line, re.I):
            break
        lines.append(line)
    text = " ".join(" ".join(lines).lower().replace("’", "'").split())
    return bool(re.search(
        r"(?:^|[.!?;,]\s*|\bplease\s+)(?:unsubscribe(?: me)?|remove me|stop)(?:\\s+please)?(?:[.!?,;]|$)"
        r"|\b(?:unsubscribe me|remove me from (?:your|the) (?:mailing |email )?list|"
        r"take me off (?:your|the) (?:mailing |email )?list|"
        r"(?:do not|don't|never) (?:contact|email|message) me(?: again)?|"
        r"stop (?:emailing|contacting|messaging|sending emails to) me|"
        r"(?:do not|don't) (?:want|wish) to receive (?:any )?(?:more|further) emails|"
        r"no (?:more|further) emails)\b", text))


def classify(raw, stamp, tid, contacts):
    msg=BytesParser(policy=policy.default).parsebytes(raw)
    sender=parseaddr(str(msg.get("From","")))[1].lower()
    title=str(msg.get("Subject",""))[:500]
    part=msg.get_body(preferencelist=("plain","html"))
    try:
        body=part.get_content()[:100000] if part else ""
        if part and part.get_content_type()=="text/html":
            parser=TextOnly()
            parser.feed(body)
            body="".join(parser.parts).strip()
        body=body[:6000]
    except (UnicodeError,LookupError):
        body=""
    known=contacts.get(sender)
    if sender.split("@")[0] in ("mailer-daemon","postmaster"):
        # Use the delivery report's structured recipient before considering Gmail's text fallback.
        recipients={}
        for section in msg.walk():
            if section.get_content_type()=="message/delivery-status":
                for item in section.get_payload():
                    addr=str(item.get("Final-Recipient","")).split(";")[-1].strip().lower()
                    if addr in contacts:
                        recipients[addr]=str(item.get("Action","")).lower()
        if not recipients and re.search(r"failed|undeliver|delivery status|returned mail|delivery incomplete",title,re.I):
            found={x.lower() for x in re.findall(r"[\w.+-]+@[\w.-]+[\w]",body) if x.lower() in contacts}
            if len(found)==1:
                recipients[found.pop()]="possible"
        for addr,action in recipients.items():
            target=contacts[addr]
            if stamp>=target["stamp"] and action in ("failed","delayed","possible"):
                yield target["domain"], {"failed":"Bounce","delayed":"Delayed","possible":"Check delivery"}[action],title,body
        return
    if not known or stamp<known["stamp"]:
        return
    refs=" ".join(str(msg.get(h,"")) for h in ("In-Reply-To","References")).split()
    linked=bool((tid and tid==known["thread"]) or (known["ref"] and known["ref"] in refs))
    auto=str(msg.get("Auto-Submitted","no")).lower()!="no" or re.search(
        r"out of (?:the )?office|automatic reply|auto.?reply",title,re.I)
    kind="Auto-reply" if auto else "Reply" if linked else "Possible reply"
    if not linked and subject(title)!=subject(known["subject"]):
        # Avoid copying unrelated same-sender correspondence.
        body=""
    if not auto and (linked or subject(title)==subject(known["subject"])) and opt_out(body):
        kind="Possible opt-out"
    yield known["domain"],kind,title,body


def fetch(contacts,known,token,last_check=0):
    for c in contacts.values():
        if c["mid"] and not c["thread"]:
            msg=request(ROOT+"messages/"+c["mid"]+"?format=metadata&metadataHeaders=Message-ID",token)
            c["thread"]=msg["threadId"]
            c["ref"]=next((h["value"] for h in msg["payload"].get("headers",[]) if h["name"].lower()=="message-id"),"")
    emails=sorted(contacts,key=lambda e:contacts[e]["stamp"])
    collected=[]
    for offset in range(0,len(emails),20):
        group=emails[offset:offset+20]
        after=max(last_check-86400,min(contacts[e]["stamp"] for e in group)//1000-1)
        senders=group+(["mailer-daemon","postmaster"] if offset==0 else [])
        query=f"after:{after} -in:sent -in:drafts {{"+" ".join("from:"+e for e in senders)+"}"
        page=""
        while True:
            params=dict(q=query,maxResults=100)
            if page:
                params["pageToken"]=page
            response=request(ROOT+"messages?"+urlencode(params),token)
            for hit in response.get("messages",[]):
                mid=hit["id"]
                if mid in known:
                    continue
                item=request(ROOT+"messages/"+mid+"?format=raw",token)
                if set(item.get("labelIds",[])) & {"DRAFT","SENT","TRASH","SPAM"}:
                    continue
                stamp=int(item["internalDate"])
                tid=item.get("threadId","")
                raw=base64.urlsafe_b64decode(item["raw"]+"===")
                for domain,kind,title,body in classify(raw,stamp,tid,contacts):
                    collected.append((mid+":"+domain,domain,stamp,kind,title,body,tid))
                    known.add(mid)
            page=response.get("nextPageToken")
            if not page:
                break
    return collected


def sync(connect,queue,path):
    if not queue or not path.exists() or not LOCK.acquire(False):
        return
    try:
        if not path.exists():
            return
        started=int(time.time())
        with closing(connect()) as db:
            contacts=tracked(db)
            last_check=(db.execute("SELECT checked FROM mailbox WHERE id=1").fetchone() or (0,))[0] or 0
            tracked_before={row[0] for row in db.execute("SELECT domain FROM threads")}
            if any(c["domain"] not in tracked_before or c["stamp"]//1000>=last_check for c in contacts.values()):
                last_check=0
            known={row[0].split(":")[0] for row in db.execute("SELECT id FROM replies")}
        if contacts:
            results=fetch(contacts,known,access(queue,path),last_check)
        else:
            results=[]
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for c in contacts.values():
                db.execute("""INSERT INTO threads(domain,thread_id,original_id) VALUES(?,?,?)
                    ON CONFLICT(domain) DO UPDATE SET thread_id=excluded.thread_id,original_id=excluded.original_id""",
                    (c["domain"],c["thread"],c["ref"]))
            # Serialize suppression writes with the manual workspace suppression action.
            # Record before committing replies so a failed ledger write is retried.
            for row in results:
                if row[3] == "Possible opt-out":
                    address = db.execute("SELECT email FROM companies WHERE domain=?", (row[1],)).fetchone()[0]
                    queue.suppression.add(address, reason="opt_out", source="Gmail reply",
                                          recorded_at=datetime.fromtimestamp(started, timezone.utc).isoformat())
                if db.execute("INSERT OR IGNORE INTO replies VALUES(?,?,?,?,?,?,?)",row).rowcount:
                    db.execute("UPDATE threads SET paused=1 WHERE domain=?",(row[1],))
            db.execute("INSERT OR REPLACE INTO mailbox VALUES(1,?,NULL)",(started,))
    except Exception as exc:
        code=getattr(exc,"code",None)
        problem="Reconnect Gmail and check permissions." if code in (401,403) else "Sync incomplete. Check connection or reconnect Gmail."
        with closing(connect()) as db, db:
            db.execute("""INSERT INTO mailbox(id,error) VALUES(1,?)
                ON CONFLICT(id) DO UPDATE SET error=excluded.error""",(problem,))
    finally:
        LOCK.release()


def view(connect,queue,path):
    with closing(connect()) as db, db:
        db.execute("BEGIN")
        last,error=db.execute("SELECT checked,error FROM mailbox WHERE id=1").fetchone() or (None,None)
        contacts=tracked(db)
        conversations=[]
        try:
            blocked={r["email"] for r in queue.suppression.entries()} if queue else set()
        except Exception:
            blocked=set(contacts)
            error="Suppression history unavailable. Reminders paused."
        for address,c in contacts.items():
            domain=c["domain"]
            stage,paused,draft=db.execute("SELECT stage,paused,draft FROM threads WHERE domain=?",(domain,)).fetchone() or (STAGES[0],0,"")
            replies=[dict(stamp=t,kind=k,title=s,body=b,thread=i) for t,k,s,b,i in db.execute(
                "SELECT stamp,kind,subject,body,thread_id FROM replies WHERE domain=? ORDER BY stamp",(domain,))]
            due,completed=db.execute("SELECT reminder,completed FROM followups WHERE domain=?",(domain,)).fetchone() or (c["stamp"]+5*86400000,None)
            conversations.append(dict(**c,email=address,stage=stage,suppressed=address in blocked,paused=bool(completed or paused or replies or stage!=STAGES[0] or address in blocked),
                                      draft=draft,replies=replies,due=due,followed=completed))
    return dict(enabled=bool(queue),connected=bool(queue and path.exists()),checked=last,
                error=error,busy=LOCK.locked(),conversations=conversations)


def edit(connect, data, queue=None):
    domain=data.get("domain")
    require(isinstance(domain,str),"Choose a prospect.")
    kind=data.get("kind")
    with closing(connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        require(db.execute("SELECT 1 FROM outbox WHERE domain=? AND reported IS NOT NULL",(domain,)).fetchone(),
                "Only sent prospects can be tracked.")
        db.execute("INSERT OR IGNORE INTO threads(domain) VALUES(?)",(domain,))
        if kind=="stage":
            stage=data.get("stage")
            require(stage in STAGES,"Unknown stage.")
            db.execute("UPDATE threads SET stage=? WHERE domain=?",(stage,domain))
        elif kind=="event":
            event=data.get("event")
            require(event in ("Reply","Bounce","Auto-reply"),"Unknown event.")
            db.execute("INSERT INTO replies VALUES(?,?,?,?,?,?,?)",
                       ("manual-"+secrets.token_hex(16),domain,int(time.time()*1000),event,"Recorded manually","",""))
            db.execute("UPDATE threads SET paused=1 WHERE domain=?",(domain,))
        elif kind in ("draft","snooze","followed"):
            stage,paused=db.execute("SELECT stage,paused FROM threads WHERE domain=?",(domain,)).fetchone()
            require(stage=="Contacted" and not paused and not db.execute(
                "SELECT 1 FROM replies WHERE domain=?",(domain,)).fetchone(), "Follow-up paused. Refresh conversations.")
            reminder,completed=db.execute("SELECT reminder,completed FROM followups WHERE domain=?",
                (domain,)).fetchone() or (None,None)
            require(completed is None,"Follow-up already recorded.")
            if queue:
                email=db.execute("SELECT email FROM companies WHERE domain=?",(domain,)).fetchone()[0]
                require(not queue.suppression.contains(email),"Address suppressed.")
            if kind in ("snooze","followed"):
                now=int(time.time()*1000)
                if reminder is None:
                    reported=db.execute("SELECT reported FROM outbox WHERE domain=?",(domain,)).fetchone()[0]
                    reminder=int(datetime.fromisoformat(reported).timestamp()*1000)+5*86400000
                require(data.get("due")==reminder,"Reminder changed. Refresh conversations.")
                if kind=="snooze":
                    days=data.get("days")
                    require(type(days) is int and days in (1,3,7),"Choose 1, 3 or 7 days.")
                    reminder=max(now,reminder)+days*86400000
                else:
                    require(data.get("confirm") is True,"Confirm the manual follow-up.")
                    completed=now
                db.execute("INSERT OR REPLACE INTO followups(domain,reminder,completed) VALUES(?,?,?)",
                           (domain,reminder,completed))
                return
            body=data.get("body")
            require(isinstance(body,str) and len(body)<=1500,"Use up to 1,500 characters.")
            require(db.execute("UPDATE threads SET draft=? WHERE domain=? AND paused=0 AND stage='Contacted'",
                    (body,domain)).rowcount,"Follow-up paused. Refresh conversations.")
        else:
            raise HTTPException(422,"Choose an action.")
