import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from fastapi import HTTPException

import server
import conversations as m
import delivery as d
from test_server import example, review_communication


def message(sender="owner@demo.example",subject="Re: Example",body="Yes, Tuesday?",extra=""):
    return f"From: Person <{sender}>\r\nSubject: {subject}\r\n{extra}\r\n{body}".encode()


class Inbox(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server,"DB",root/"workspace.db"))
        queue=d.Queue(d.GmailConfig("client","sender-secret",d.OWNER,"hello@example.org",
                                    database_path=str(root/"ledger.db"),client_secret="dummy"))
        queue.suppression.path.touch()
        self.q=self.enterContext(patch.object(server,"QUEUE",queue))
        self.path=m.token_path(server.DB)
        batch=example()
        self.action("import",batch=batch)
        review_communication(self.action,batch)
        self.action("review",domains=["demo.example"],stage="shortlist")
        self.action("approve",domains=["demo.example"])
        self.action("report",domains=["demo.example"])
        self.target=self.box()["conversations"][0]
        self.contacts={self.target["email"]:dict(self.target,thread="T1",ref="<ref@site.org>")}
        self.stamp=self.target["stamp"]+2000

    def action(self,kind,**kw):
        return server.write(dict(rev=server.read()["rev"],action=dict(kind=kind,**kw)))

    def box(self):
        return server.conversations()

    def parse(self,raw,thread="T1"):
        return list(m.classify(raw,self.stamp,thread,self.contacts))

    def test_reply_link_and_mismatch(self):
        self.assertEqual(self.parse(message())[0][1],"Reply")
        self.assertEqual(self.parse(message(extra="In-Reply-To: <ref@site.org>\r\n"),"other")[0][1],"Reply")
        other=self.parse(message(subject="unrelated"),"T2")[0]
        self.assertEqual(other[1],"Possible reply")
        self.assertEqual(other[-1],"")
        self.assertFalse(self.parse(message(sender="somebody@example.net")))
        self.assertFalse(list(m.classify(message(),1,"T1",self.contacts)))

    def test_auto_and_opt_out(self):
        self.assertEqual(self.parse(message(extra="Auto-Submitted: auto-replied\r\n"))[0][1],"Auto-reply")
        self.assertEqual(self.parse(message(body="Unsubscribe please"))[0][1],"Possible opt-out")

    def test_bounces(self):
        for action,expected in [("failed","Bounce"),("delayed","Delayed")]:
            data=message("mailer-daemon@example.org","Notice",
                         "Final-Recipient: rfc822; owner@demo.example\r\nAction: "+action+"\r\n",
                         "Content-Type: message/delivery-status\r\n")
            self.assertEqual(self.parse(data)[0][1],expected)
        self.assertFalse(self.parse(message("postmaster@server.org","Undeliverable","unknown address")))
        self.assertEqual(self.parse(message("postmaster@server.org","Undeliverable","owner@demo.example"))[0][1],"Check delivery")

    def test_no_connection_no_requests(self):
        with patch.object(m,"request") as req:
            server.inbox_action({"kind":"sync"})
            req.assert_not_called()

    def test_separate_oauth_and_wrong_account(self):
        auth=parse_qs(urlsplit(m.start(self.q)["url"]).query)
        self.assertEqual(auth["scope"],[m.SCOPE])
        answers=[dict(access_token="fake",scope=m.SCOPE,refresh_token="reader"),dict(emailAddress="other@example.org")]
        with patch.object(m,"request",side_effect=answers),self.assertRaises(HTTPException):
            m.authorize(self.q,self.path,auth["state"][0],"code")
        self.assertFalse(self.path.exists())
        answers[1]["emailAddress"]=d.OWNER
        auth=parse_qs(urlsplit(m.start(self.q)["url"]).query)
        with patch.object(m,"request",side_effect=answers):
            m.authorize(self.q,self.path,auth["state"][0],"code")
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        with self.assertRaises(HTTPException):
            m.authorize(self.q,self.path,auth["state"][0],"code")
        self.assertNotIn("reader",json.dumps(server.read()))
        m.disconnect(self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.q.config.refresh_token,"sender-secret")

    def test_sync_pages_idempotent_and_paused(self):
        self.path.touch()
        def response(url,token):
            if "format=raw" in url:
                return dict(internalDate=str(self.stamp),threadId="T1",raw=base64.urlsafe_b64encode(message()).decode())
            if "pageToken=next" in url:
                return {"messages":[{"id":"M1"}]}
            return {"nextPageToken":"next"}
        with patch.object(m,"access",return_value="access"),patch.object(m,"request",side_effect=response):
            for _ in range(2):
                m.sync(server.connect,self.q,self.path)
        view=self.box()
        self.assertIsNone(view["error"])
        current=view["conversations"][0]
        self.assertTrue(current["paused"])
        self.assertEqual(len(current["replies"]),1)
        self.assertNotIn("Tuesday",json.dumps(server.read()))
        with self.assertRaises(HTTPException):
            m.edit(server.connect,dict(kind="draft",domain="demo.example",body="Reminder"))

    def test_manual_and_pipeline(self):
        for kind,field,value in [("draft","body","Check in"),("stage","stage","Meeting"),("event","event","Reply")]:
            m.edit(server.connect,{"kind":kind,"domain":"demo.example",field:value})
        c=self.box()["conversations"][0]
        self.assertEqual(c["stage"],"Meeting")
        self.assertEqual(c["draft"],"Check in")
        self.assertTrue(c["paused"])
        self.assertEqual(c["replies"][0]["kind"],"Reply")
        self.assertFalse(self.q.listing())

    def test_suppression_pauses(self):
        self.action("suppress",email=self.target["email"])
        self.assertTrue(self.box()["conversations"][0]["paused"])
        with self.assertRaises(HTTPException):
            server.inbox_action(dict(kind="draft",domain="demo.example",body="Reminder"))

    def test_failure_redaction(self):
        self.path.touch()
        with patch.object(m,"access",side_effect=ValueError("secret")):
            m.sync(server.connect,self.q,self.path)
        self.assertTrue(self.box()["error"])
        self.assertNotIn("secret",str(self.box()))

    def test_html_reply_is_plain_text(self):
        raw=message(body='<html><head><style>PRIVATE</style></head><body>Yes<img src="https://example.org/tracker"></body></html>',
                    extra="Content-Type: text/html; charset=utf-8\r\n")
        self.assertEqual(self.parse(raw)[0][-1],"Yes")

    def test_message_id_and_thread_lookup(self):
        self.contacts["owner@demo.example"].update(mid="101",thread=None)
        payload=dict(threadId="T1",payload=dict(headers=[dict(name="Message-ID",value="<sent>")]))
        with patch.object(m,"request",side_effect=[payload,{}]) as req:
            m.fetch(self.contacts,set(),"mock")
            self.assertIn("format=metadata",req.call_args_list[0].args[0])
        self.assertEqual(self.contacts["owner@demo.example"]["ref"],"<sent>")

    def reminder(self, kind, **options):
        return server.inbox_action(dict(kind=kind, domain="demo.example", due=self.target["due"], **options))

    def test_postpone_persists_and_stale_actions_fail(self):
        self.reminder("snooze", days=3)
        self.assertEqual(self.box()["conversations"][0]["due"], self.target["due"]+3*86400000)
        with self.assertRaises(HTTPException):
            self.reminder("followed", confirm=True)
        self.assertIsNone(self.box()["conversations"][0]["followed"])

    def test_overdue_postpone_from_now(self):
        with patch.object(m.time, "time", return_value=self.target["due"]/1000+3600):
            self.reminder("snooze", days=1)
        self.assertEqual(self.box()["conversations"][0]["due"], self.target["due"]+90000000)

    def test_followed_once_manual_only(self):
        with self.assertRaises(HTTPException):
            self.reminder("followed")
        with patch.object(d,"send_approved") as send:
            self.reminder("followed", confirm=True)
            send.assert_not_called()
        current=self.box()["conversations"][0]
        self.assertTrue(current["paused"])
        self.assertTrue(current["followed"])
        self.assertEqual(current["stamp"],self.target["stamp"])
        for kind in ("followed","snooze","draft"):
            with self.assertRaises(HTTPException):
                self.reminder(kind, confirm=True,days=1,body="draft")

    def test_incoming_reply_holds_even_after_snooze(self):
        self.reminder("snooze", days=1)
        self.target=self.box()["conversations"][0]
        self.reminder("event",event="Reply")
        with self.assertRaises(HTTPException):
            self.reminder("followed", confirm=True)
        with self.assertRaises(HTTPException):
            self.reminder("snooze", days=1)

    def test_invalid_snooze_and_stage_hold(self):
        for days in (0,True,-3,2,"7"):
            with self.assertRaises(HTTPException):
                self.reminder("snooze",days=days)
        self.reminder("stage",stage="Won")
        with self.assertRaises(HTTPException):
            self.reminder("followed",confirm=True)
