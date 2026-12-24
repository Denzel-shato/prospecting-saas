import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import server
import delivery
from test_server import example, review_communication

class Communication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(server, "DB", Path(tmp.name)/"workspace.sqlite3")
        p.start()
        self.addCleanup(p.stop)
        self.batch = example()
        self.action("import", batch=self.batch)
        self.domain = self.batch["items"][0]["domain"]
        self.entry = dict(batch_id=self.batch["batch_id"], domain=self.domain,
                          email=self.batch["items"][0]["contact"]["email"],
                          score=95, draft=dict(subject="Workflow question", body="Reviewed message"), status="ready")
        self.action("review", domains=[self.domain], stage="shortlist")

    def action(self, kind, **kwargs):
        return server.write(dict(rev=server.read()["rev"], action=dict(kind=kind, **kwargs)))

    def test_review_required_then_edit_invalidates(self):
        with self.assertRaises(HTTPException):
            self.action("approve", domains=[self.domain])
        self.action("communication_import", items=[self.entry])
        self.assertEqual(server.read()["edits"][self.domain]["communication"], "ready")
        self.action("approve", domains=[self.domain])
        self.action("draft", domain=self.domain, draft=dict(subject="Edited", body="Changed"))
        self.assertEqual(server.read()["edits"][self.domain]["communication"], "awaiting")
        with self.assertRaises(HTTPException):
            self.action("approve", domains=[self.domain])

    def test_score_and_duplicate_still_rejected_but_identity_may_refresh(self):
        before = server.read()
        for bad in (dict(self.entry,score=89), self.entry):
            with self.assertRaises(HTTPException):
                self.action("communication_import", items=[self.entry,bad])
            self.assertEqual(server.read(),before)
        refreshed = dict(self.entry,email="contact@demo.example",batch_id="new-phase3-batch")
        self.action("communication_import",items=[refreshed])
        state = server.read()
        prospect = next(p for b in state["batches"] for p in b["items"] if p["domain"]==self.domain)
        self.assertEqual(prospect["contact"]["email"],"contact@demo.example")
        self.assertEqual(state["edits"][self.domain]["communication"],"ready")

    def test_only_explicit_ready_rows_can_be_imported(self):
        before = server.read()
        for bad in (dict(self.entry, status="hold"), dict(self.entry, status="awaiting"),
                    {k:v for k,v in self.entry.items() if k != "status"}):
            with self.assertRaises(HTTPException):
                self.action("communication_import", items=[bad])
            self.assertEqual(server.read(), before)

    def test_sent_locked(self):
        self.action("communication_import",items=[self.entry])
        self.action("approve",domains=[self.domain])
        self.action("report",domains=[self.domain])
        before=server.read()
        with self.assertRaises(HTTPException):
            self.action("communication_import",items=[self.entry])
        self.assertEqual(server.read(),before)

class CommunicationWorkflows(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root
        queue = delivery.Queue(delivery.GmailConfig("fake", "fake", delivery.OWNER, "hello@example.org",
                                                    database_path=str(root/"ledger.db")))
        queue.suppression.path.touch()
        self.q = queue
        self.enterContext(patch.object(server, "DB", root/"workspace.db"))
        self.enterContext(patch.object(server, "QUEUE", queue))
        self.batch = example("one.example")
        self.batch["items"] += example("two.example")["items"]
        self.domains = ["one.example", "two.example"]
        self.action("import", batch=self.batch)
        self.action("review", domains=self.domains, stage="shortlist")

    def action(self, kind, **kwargs):
        return server.write(dict(rev=server.read()["rev"], action=dict(kind=kind, **kwargs)))

    def rejected(self, kind, **kwargs):
        before = server.read()
        with self.assertRaises(HTTPException) as raised:
            self.action(kind, **kwargs)
        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(server.read(), before)

    def message(self, item):
        return dict(domain=item["domain"], recipient=item["contact"]["email"],
                    subject=item["draft"]["subject"], body=item["draft"]["body"]+delivery.FOOTER,
                    sender_identity=delivery.info(self.q)["sender"], reply_to=self.q.config.reply_to)

    def send(self):
        return dict(items=[dict(domain=p["domain"], message=self.message(p)) for p in self.batch["items"]],
                    confirm=True, checks_confirmed=True)

    def schedule(self):
        return dict(items=[dict(domain=p["domain"], message=self.message(p), source="Mock check",
                                checks=dict.fromkeys(delivery.CHECKS, True)) for p in self.batch["items"]],
                    due="now", confirm=True)

    def test_bulk_paths_need_every_recipient_reviewed(self):
        review_communication(self.action, self.batch, "one.example")
        self.rejected("approve", domains=self.domains)
        self.rejected("send_shortlisted", **self.send())
        self.rejected("schedule", **self.schedule())
        review_communication(self.action, self.batch, "two.example")
        state = self.action("send_shortlisted", **self.send())
        self.assertTrue(all(state["edits"][d]["delivery"]["status"] == "scheduled" for d in self.domains))

    def test_cancelled_job_can_be_edited_and_reviewed_again(self):
        review_communication(self.action, self.batch)
        self.action("approve", domains=self.domains)
        job = self.action("schedule", **self.schedule())["edits"]["one.example"]["delivery"]["job"]
        self.rejected("communication_import", items=[dict(
            batch_id=self.batch["batch_id"], domain="one.example", email="owner@one.example",
            score=95, draft=self.batch["items"][0]["draft"], status="ready")])
        self.action("cancel_delivery", job=job)
        self.action("draft", domain="one.example", draft=dict(subject="New", body="New body"))
        self.rejected("approve", domains=["one.example"])
        review_communication(self.action, self.batch, "one.example")
        self.action("approve", domains=["one.example"])

    def restore(self, data):
        self.enterContext(patch.object(server, "DB", self.root/"restored.db"))
        return self.action("restore", data=data)

    def test_restore_keeps_the_review_requirement(self):
        review_communication(self.action, self.batch, "one.example")
        data = server.read()
        self.assertEqual([data["edits"][d]["communication"] for d in self.domains], ["ready", "awaiting"])
        edits = self.restore(data)["edits"]
        for domain in self.domains:
            self.assertEqual(edits[domain]["communication"], "awaiting")
            self.rejected("approve", domains=[domain])
        self.rejected("send_shortlisted", **self.send())
        review_communication(self.action, self.batch)
        self.action("approve", domains=self.domains)

    def test_restore_rejects_unknown_state_atomically(self):
        data = server.read()
        data["edits"]["two.example"]["communication"] = "approved"
        self.enterContext(patch.object(server, "DB", self.root/"restored.db"))
        self.rejected("restore", data=data)

    def test_restore_of_snapshot_without_communication_state(self):
        data = server.read()
        for edit in data["edits"].values():
            del edit["communication"]
        self.restore(data)
        self.action("approve", domains=self.domains)

    def test_history_hold_blocks_communication_import(self):
        self.action("history", values=["owner@one.example"])
        self.rejected("communication_import", items=[dict(
            batch_id=self.batch["batch_id"], domain="one.example", email="owner@one.example",
            score=95, draft=self.batch["items"][0]["draft"], status="ready")])

    def test_one_opt_out_does_not_block_other_communication_imports(self):
        self.q.suppression.add("owner@one.example", reason="opt_out", source="test", recorded_at="today")
        entries = [
            dict(batch_id=self.batch["batch_id"], domain=p["domain"], email=p["contact"]["email"],
                 score=95, draft=dict(subject="Workflow question", body="Reviewed message"), status="ready")
            for p in self.batch["items"]
        ]
        state = self.action("communication_import", items=entries)
        self.assertEqual(state["edits"]["one.example"]["communication"], "awaiting")
        self.assertEqual(state["edits"]["two.example"]["communication"], "ready")
        self.assertIn("skipped 1 blocked prospect", state["activity"][0]["label"])

    def test_follow_up_draft_leaves_the_review_intact(self):
        review_communication(self.action, self.batch)
        self.action("approve", domains=["one.example"])
        self.action("report", domains=["one.example"])
        server.inbox_action(dict(kind="draft", domain="one.example", body="Following up"))
        self.assertEqual(server.read()["edits"]["one.example"]["communication"], "ready")

    def test_existing_database_without_requirements_table(self):
        with closing(server.connect()) as db, db:
            db.execute("DROP TABLE communication_required")
        self.assertNotIn("communication", server.read()["edits"]["one.example"])
        self.action("approve", domains=self.domains)

    def test_reconnecting_keeps_scores(self):
        review_communication(self.action, self.batch)
        for _ in range(2):
            server.connect().close()
        self.assertEqual(server.read()["edits"]["one.example"]["communication"], "ready")


if __name__ == "__main__":
    unittest.main()
