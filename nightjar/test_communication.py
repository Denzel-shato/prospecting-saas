import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import server
from test_server import example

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
                          score=95, draft=dict(subject="Workflow question", body="Reviewed message"))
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

    def test_bad_identity_score_and_duplicate_rollback(self):
        before = server.read()
        for bad in (dict(self.entry,email="other@example.com"), dict(self.entry,score=89),
                    dict(self.entry,batch_id="wrong"), self.entry):
            with self.assertRaises(HTTPException):
                self.action("communication_import", items=[self.entry,bad])
            self.assertEqual(server.read(),before)
        for bad in (dict(self.entry,email="other@example.com"),dict(self.entry,score=89)):
            with self.assertRaises(HTTPException):
                self.action("communication_import",items=[bad])
            self.assertEqual(server.read(),before)

    def test_sent_locked(self):
        self.action("communication_import",items=[self.entry])
        self.action("approve",domains=[self.domain])
        self.action("report",domains=[self.domain])
        before=server.read()
        with self.assertRaises(HTTPException):
            self.action("communication_import",items=[self.entry])
        self.assertEqual(server.read(),before)

if __name__ == "__main__":
    unittest.main()
