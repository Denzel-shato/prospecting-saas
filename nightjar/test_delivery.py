import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
import server
import delivery as d
from test_server import example, review_communication


class Dispatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.q = d.Queue(d.GmailConfig("fake","fake","denzelshato.business@gmail.com",
            "hello@denzelshato.com",daily_limit=10,per_run_limit=5,database_path=str(root/"delivery.db")))
        self.q.suppression.path.touch()
        for name,value in (("DB",root/"workspace.db"),("QUEUE",self.q)):
            self.enterContext(patch.object(server,name,value))
        self.calls = []
        self.domains = ["one.example","two.example"]
        batch = example(self.domains[0])
        batch["items"].extend(example(self.domains[1])["items"])
        self.write("import",batch=batch)
        review_communication(self.write,batch)
        self.write("review",stage="shortlist",domains=self.domains)
        self.write("approve",domains=self.domains)
        self.items = []
        for p in batch["items"]:
            domain = p["domain"]
            message=dict(domain=domain,recipient=p["contact"]["email"],subject=p["draft"]["subject"],
                         body=p["draft"]["body"]+d.FOOTER,sender_identity=d.info(self.q)["sender"],
                         reply_to=self.q.config.reply_to)
            self.items.append(dict(domain=domain,message=message,checks=dict.fromkeys(d.CHECKS,True),source="Mock check"))

    def write(self,kind,**kw):
        return server.write(dict(rev=server.read()["rev"],action=dict(kind=kind,**kw)))

    def schedule(self,items=None,due="now"):
        return self.write("schedule",items=items or self.items,due=due,confirm=True)

    def run_job(self,fail=False):
        def fake(c,t,m):
            self.calls.append(m["recipient"])
            if fail and len(self.calls)==2:
                raise TimeoutError()
            return "mock-id"
        return d.tick(server.connect,self.q,sender=fake,token_provider=lambda c:"fake")

    def quick(self, items=None, **overrides):
        payload = dict(items=[{k: x[k] for k in ("domain","message")}
                              for x in (self.items if items is None else items)],
                       confirm=True, checks_confirmed=True)
        payload.update(overrides)
        return self.write("send_shortlisted",**payload)

    def test_quick_single_without_approval(self):
        self.write("revoke",domains=self.domains)
        data=self.quick(self.items[:1])
        self.assertEqual(data["edits"]["one.example"]["delivery"]["status"],"scheduled")
        self.assertNotIn("reported",data["edits"]["one.example"])
        self.assertEqual(data["gmail"]["readyRemaining"],9)
        self.assertTrue(self.run_job())
        self.assertEqual(self.calls,["owner@one.example"])
        self.assertTrue(server.read()["edits"]["one.example"]["reported"])
        with self.assertRaises(HTTPException):
            self.quick(self.items[:1])

    def test_quick_all_splits_without_extra_confirmation(self):
        self.write("revoke",domains=self.domains)
        self.q.config=d.replace(self.q.config,per_run_limit=1)
        data=self.quick()
        self.assertNotEqual(data["edits"]["one.example"]["delivery"]["job"],
                            data["edits"]["two.example"]["delivery"]["job"])
        self.assertEqual(data["gmail"]["readyRemaining"],8)
        self.assertTrue(self.run_job())
        self.assertTrue(self.run_job())
        self.assertFalse(self.run_job())
        self.assertEqual(set(self.calls),{"owner@one.example","owner@two.example"})

    def test_quick_confirm_stale_and_atomic_rollback(self):
        self.write("revoke",domains=self.domains)
        self.q.config=d.replace(self.q.config,per_run_limit=1)
        for overrides in (dict(confirm=False),dict(checks_confirmed=False)):
            with self.assertRaises(HTTPException):
                self.quick(**overrides)
        self.items[1]["message"]["body"]="stale"
        with self.assertRaises(HTTPException):
            self.quick()
        self.assertFalse(any("approved" in edit or "delivery" in edit
                             for edit in server.read()["edits"].values()))
        self.assertFalse(self.run_job())

    def test_quick_holds_duplicates_suppression_and_limits(self):
        self.write("revoke",domains=self.domains)
        self.q.config=d.replace(self.q.config,daily_limit=1)
        with self.assertRaises(HTTPException):
            self.quick()
        self.write("review",stage="hold",domains=self.domains[:1])
        with self.assertRaises(HTTPException):
            self.quick(self.items[:1])
        self.write("review",stage="shortlist",domains=self.domains[:1])
        self.write("suppress",email="owner@one.example")
        with self.assertRaises(HTTPException):
            self.quick(self.items[:1])
        self.quick(self.items[1:])
        self.assertEqual(server.read()["gmail"]["readyRemaining"],0)
        with self.assertRaises(HTTPException):
            self.quick(self.items[1:])
        self.run_job()
        self.assertEqual(self.calls,["owner@two.example"])

    def test_quick_checks_prior_history(self):
        self.write("revoke",domains=self.domains)
        self.q.ledger.claim("prior","different","owner@one.example",d.now())
        with self.assertRaises(HTTPException):
            self.quick()
        self.assertFalse(self.run_job())

    def test_quick_rejects_manual_sent(self):
        self.write("report",domains=self.domains[:1])
        with self.assertRaises(HTTPException):
            self.quick()
        self.assertFalse(self.run_job())

    def test_single_and_duplicate(self):
        self.schedule(self.items[:1])
        self.assertTrue(self.run_job())
        self.assertFalse(self.run_job())
        self.assertEqual(len(self.calls),1)
        edit = server.read()["edits"]["one.example"]
        self.assertTrue(edit["reported"])
        self.assertEqual(edit["delivery"]["messageId"],"mock-id")
        with self.assertRaises(HTTPException):
            self.schedule(self.items[:1])

    def test_atomic_claim(self):
        self.schedule()
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _: self.run_job(),range(2)))
        self.assertEqual(sum(results),1)
        self.assertEqual(len(set(self.calls)),2)

    def test_delayed_locked_cancel(self):
        data=self.schedule(due=(d.now()+timedelta(hours=1)).isoformat())
        self.assertFalse(self.run_job())
        with self.assertRaises(HTTPException):
            self.write("draft",domain="one.example",draft=dict(subject="edit",body="new"))
        with self.assertRaises(HTTPException):
            self.write("revoke",domains=self.domains)
        self.write("cancel_delivery",job=data["edits"]["one.example"]["delivery"]["job"])
        self.write("revoke",domains=self.domains)
        self.assertFalse(self.run_job())

    def test_fail_closed(self):
        with self.assertRaises(HTTPException):
            self.write("schedule",items=self.items,due="now")
        with patch.object(server,"QUEUE",None),self.assertRaises(HTTPException):
            self.schedule()
        self.items[1]["checks"]["email_verified"]=False
        with self.assertRaises(HTTPException):
            self.schedule()
        self.items[0]["message"]["body"]="tampered"
        with self.assertRaises(HTTPException):
            self.schedule(self.items[:1])
        self.assertFalse(self.run_job())

    def test_suppression_after_schedule(self):
        self.schedule()
        self.write("suppress",email="owner@two.example")
        self.run_job()
        self.assertFalse(self.calls)
        self.assertEqual(server.read()["edits"]["one.example"]["delivery"]["status"],"blocked")

    def test_partial_never_retries(self):
        self.schedule()
        self.run_job(True)
        edits=server.read()["edits"]
        self.assertTrue(edits["one.example"]["reported"])
        self.assertEqual(edits["two.example"]["delivery"]["outcome"],"outcome_unknown")
        self.assertNotIn("reported",edits["two.example"])
        self.assertFalse(self.run_job())
        with self.assertRaises(HTTPException):
            self.schedule(self.items[1:])

    def test_missed_window(self):
        self.schedule()
        with patch.object(d,"now",return_value=d.now()+timedelta(hours=1)):
            self.run_job()
        self.assertFalse(self.calls)

    def test_restore_resets_approval_preserves_sent(self):
        data=self.write("report",domains=self.domains[:1])
        with patch.object(server,"DB",server.DB.with_name("new.db")):
            edits=self.write("restore",data=data)["edits"]
            self.assertNotIn("approved",edits["two.example"])
            self.assertTrue(edits["one.example"]["reported"])
            self.assertFalse(self.run_job())

    def test_prior_campaign_attempt(self):
        self.q.ledger.claim("prior","different","owner@one.example",d.now())
        with self.assertRaises(HTTPException):
            self.schedule()
        self.assertFalse(self.run_job())

    def test_tampered_job(self):
        self.schedule()
        db=server.connect()
        with db:
            db.execute("UPDATE dispatch SET record='{}'")
        db.close()
        self.run_job()
        self.assertFalse(self.calls)
        self.assertEqual(server.read()["edits"]["one.example"]["delivery"]["status"],"hold")

class ConfigTests(unittest.TestCase):
    def test_mac_setup_keeps_original_ledger_and_does_not_recreate_missing_suppression(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(d.os.environ,{"PROSPECTR_PILOT":path},clear=True):
            (Path(path)/".env").write_text("GMAIL_CLIENT_ID=fake\nGMAIL_CLIENT_SECRET=test\n"
                "GMAIL_REFRESH_TOKEN=fake\nGMAIL_SENDER_EMAIL=denzelshato.business@gmail.com\n"
                "GMAIL_REPLY_TO=hello@denzelshato.com\nGMAIL_DAILY_LIMIT=50\nGMAIL_PER_RUN_LIMIT=20\n")
            with self.assertRaises(d.GmailDeliveryError):
                d.configure()
            with patch("builtins.input",return_value="NEW"):
                queue=d.configure(setup=True)
            self.assertGreater(queue.config.daily_limit, 1_000_000)
            self.assertGreater(queue.config.per_run_limit, 1_000_000)
            self.assertEqual(queue.ledger.path,d.configure().ledger.path)
            queue.suppression.path.unlink()
            with self.assertRaises(d.GmailDeliveryError):
                d.configure(setup=True)


class OwnerTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.q = d.Queue(d.GmailConfig("fake", "fake", d.OWNER, "hello@denzelshato.com",
                                       database_path=str(root / "ledger.db")))
        self.q.suppression.path.touch()
        self.confirmation = {"confirm": d.OWNER}
        self.token = self.enterContext(patch("vm1.gmail_delivery._refresh_access_token",return_value="mock"))
        self.send = self.enterContext(patch("vm1.gmail_delivery._send_one",return_value="test-id"))

    def test_fixed_recipient_replay_and_limit(self):
        before = d.info(self.q)["remaining"]
        d.owner_check(self.q,self.confirmation)
        self.assertEqual(self.send.call_args.args[2]["recipient"], d.OWNER)
        self.assertEqual(d.info(self.q)["remaining"], before - 1)
        self.assertEqual(d.test_status(self.q),"sent")
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,self.confirmation)
        self.send.assert_called_once()

    def test_reject_wrong_recipient_disabled_and_suppressed(self):
        for q,body in [(None,self.confirmation),(self.q,{}),(self.q,{"confirm":"another@example.com"}),
                       (self.q,dict(self.confirmation,to="another@example.com"))]:
            with self.assertRaises(HTTPException):
                d.owner_check(q,body)
        self.q.suppression.add(d.OWNER,reason="opt_out",source="test",recorded_at=d.now().isoformat())
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,self.confirmation)
        self.token.assert_not_called()
        self.send.assert_not_called()

    def test_uncertain_attempt_is_locked(self):
        self.send.side_effect=TimeoutError()
        for _ in range(2):
            with self.assertRaises(HTTPException):
                d.owner_check(self.q,self.confirmation)
        self.assertEqual(d.test_status(self.q),"outcome_unknown")
        self.send.assert_called_once()

    def test_legacy_unknown_requires_separate_confirmation(self):
        before = d.info(self.q)["remaining"]
        self.q.ledger.claim(d.SELF_TEST,d.SELF_TEST,d.OWNER,d.now())
        self.q.ledger.finish(d.SELF_TEST,"outcome_unknown",now=d.now())
        self.assertTrue(d.info(self.q)["retryTest"])
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,self.confirmation)
        recovery=dict(self.confirmation,checkedSentAndMissing=True)
        d.owner_check(self.q,recovery)
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,recovery)
        self.send.assert_called_once()
        self.assertEqual(d.info(self.q)["remaining"], before - 2)
        self.assertEqual(d.info(self.q)["ownerTest"],"sent")
        self.assertFalse(d.info(self.q)["retryTest"])

    def test_owner_check_redacts_google_response_and_locks_second_failure(self):
        import io
        import vm1.gmail_delivery as gmail
        self.send.side_effect=TimeoutError()
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,self.confirmation)
        self.assertIn("timed out",d.info(self.q)["testDetail"])
        raw=b'{"error":{"message":"PRIVATE","details":[{"reason":"SERVICE_DISABLED"}]}}'
        error=d.HTTPError("https://example.com",403,"PRIVATE",{},io.BytesIO(raw))
        with patch.object(gmail,"urlopen",side_effect=error):
            self.send.side_effect=error
            with self.assertRaises(HTTPException):
                d.owner_check(self.q,dict(self.confirmation,checkedSentAndMissing=True))
        state=d.info(self.q)
        self.assertIn("403",state["testDetail"])
        self.assertIn("Enable the Gmail API",state["testDetail"])
        self.assertNotIn("PRIVATE",str(state))
        self.assertTrue(state["retryTest"])
        self.assertEqual(state["ownerTest"],"rejected")
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,dict(self.confirmation,checkedSentAndMissing=True))
        self.send.side_effect=None
        confirmed=dict(self.confirmation,checkedSentAndMissing=True,enabledAfter=state["apiRecovery"])
        d.owner_check(self.q,confirmed)
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,confirmed)
        self.assertEqual(d.info(self.q)["ownerTest"],"sent")

    def test_original_api_disabled_recovery_requires_fresh_confirmation(self):
        key=d.SELF_TEST+"-recovery"
        self.q.ledger.claim(key,key,d.OWNER,d.now())
        self.q.ledger.finish(key,"outcome_unknown",now=d.now(),
            detail="Gmail HTTP 403. Enable the Gmail API in the OAuth project.")
        state=d.info(self.q)
        self.assertTrue(state["apiRecovery"])
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,dict(self.confirmation,checkedSentAndMissing=True,enabledAfter="stale"))
        self.send.assert_not_called()
        self.send.side_effect=TimeoutError()
        with self.assertRaises(HTTPException):
            d.owner_check(self.q,dict(self.confirmation,checkedSentAndMissing=True,enabledAfter=state["apiRecovery"]))
        self.assertFalse(d.info(self.q)["retryTest"])

    def test_nested_dns_error(self):
        err = d.GmailDeliveryError("private")
        err.__cause__ = d.URLError(d.socket.gaierror("private"))
        self.assertIn("DNS",d.failure_detail(err))
