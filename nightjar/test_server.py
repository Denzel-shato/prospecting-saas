import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request
import hashlib
import secrets
import time
import server


def example(domain="demo.example"):
    def fill(node):
        if node["type"] == "object":
            return {k: fill(v) if "type" in v else v.get("const", v.get("enum", [None])[0])
                    for k, v in node["properties"].items() if k in node["required"]}
        if node["type"] == "array":
            return [fill(node["items"])]
        return {"date": "2026-01-01", "email": "owner@" + domain,
                "uri": "https://" + domain}.get(node.get("format"), "Example")
    batch = fill(server.SCHEMA)
    batch["items"][0]["domain"] = domain
    return batch


def review_communication(write, batch, *domains):
    """Import scored communication results for the batch's own drafts, via the production action."""
    write("communication_import", items=[
        dict(batch_id=batch["batch_id"], domain=p["domain"], email=p["contact"]["email"],
             score=95, draft=p["draft"])
        for p in batch["items"] if not domains or p["domain"] in domains])


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = patch.object(server, "DB", Path(tmp.name) / "workspace.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.original = example()
        server.write(dict(rev=0, action=dict(kind="import", batch=self.original)))

    def test_owner_session_tokens_are_hashed_and_expire(self):
        token = secrets.token_hex(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        now = int(time.time())
        with server.closing(server.session_db()) as db, db:
            db.execute("INSERT INTO owner_sessions(token_hash,expires,created) VALUES(?,?,?)", (digest, now + 60, now))
        request = Request({"type": "http", "headers": [(b"cookie", (server.SESSION_COOKIE + "=" + token).encode())]})
        self.assertTrue(server.current_session(request))
        self.assertFalse(server.current_session(Request({"type":"http","headers":[]})))
        with server.closing(server.session_db()) as db, db:
            db.execute("UPDATE owner_sessions SET expires=? WHERE token_hash=?", (now - 1, digest))
        self.assertFalse(server.current_session(request))

    def test_password_hash_is_salted_and_not_plaintext(self):
        salt = hashlib.sha256(b"prospectr-owner-password-v1").digest()[:16]
        hashed = server.owner_password_hash("a-long-test-password", salt)
        self.assertEqual(len(hashed), 32)
        self.assertNotEqual(hashed, b"a-long-test-password")
        self.assertEqual(hashed, server.owner_password_hash("a-long-test-password", salt))
        self.assertNotEqual(hashed, server.owner_password_hash("different-password", salt))

    def test_review_preserves_input_across_connections(self):
        server.write(dict(rev=1, action=dict(kind="review", domains=["demo.example"], stage="hold")))
        server.write(dict(rev=2, action=dict(kind="draft", domain="demo.example",
                                            draft=dict(subject="Subject", body="Changed"))))
        state = server.read()
        self.assertEqual(state["batches"], [self.original])
        self.assertEqual(state["edits"]["demo.example"]["stage"], "hold")
        self.assertEqual(state["edits"]["demo.example"]["draft"]["body"], "Changed")
        self.assertEqual(state["rev"], 3)

    def test_atomic_duplicate_import(self):
        batch = example("fresh.example")
        batch["batch_id"] = "new"
        batch["items"].append(self.original["items"][0])
        with self.assertRaises(HTTPException):
            server.write(dict(rev=1, action=dict(kind="import", batch=batch)))
        self.assertEqual(server.read()["batches"], [self.original])

    def test_stale_tab(self):
        with self.assertRaises(HTTPException) as raised:
            server.write(dict(rev=0, action=dict(kind="review", domains=["demo.example"], stage="hold")))
        self.assertEqual(raised.exception.status_code, 409)

    def test_no_sending_state(self):
        with self.assertRaises(HTTPException):
            server.write(dict(rev=1, action=dict(kind="review", domains=["demo.example"], stage="approved")))
        self.assertEqual(server.read()["rev"], 1)

    def test_bulk_rollback(self):
        before = server.read()
        with self.assertRaises(HTTPException):
            server.write(dict(rev=1, action=dict(kind="review", domains=["demo.example","missing.example"],
                                                stage="rejected")))
        self.assertEqual(server.read(), before)



    def action(self, kind, **kw):
        return server.write(dict(rev=server.read()["rev"], action=dict(kind=kind, **kw)))

    def test_outbox_atomic_approval_and_revocation(self):
        domains = ["demo.example"]
        with self.assertRaises(HTTPException):
            self.action("approve", domains=domains)
        self.action("review", domains=domains, stage="shortlist")
        review_communication(self.action, self.original)
        before = server.read()
        with self.assertRaises(HTTPException):
            self.action("approve", domains=domains+["missing.example"])
        self.assertEqual(server.read(), before)
        self.action("approve", domains=domains)
        self.assertIn("approved",server.read()["edits"][domains[0]])
        self.action("revoke", domains=domains)
        self.assertNotIn("approved",server.read()["edits"][domains[0]])

    def test_draft_and_stage_invalidate_approval(self):
        domains = ["demo.example"]
        self.action("review", domains=domains, stage="shortlist")
        review_communication(self.action, self.original)
        self.action("approve", domains=domains)
        self.action("draft", domain=domains[0], draft={"subject":"Change","body":"Revised"})
        self.assertNotIn("approved", server.read()["edits"][domains[0]])
        with self.assertRaises(HTTPException):
            self.action("approve", domains=domains)
        review_communication(self.action, self.original)
        self.action("approve", domains=domains)
        self.action("review", domains=domains, stage="hold")
        self.assertNotIn("approved", server.read()["edits"][domains[0]])

    def test_manual_record_requires_approval_and_blocks_repeat(self):
        domains = ["demo.example"]
        self.action("review", domains=domains, stage="shortlist")
        with self.assertRaises(HTTPException):
            self.action("report", domains=domains)
        review_communication(self.action, self.original)
        self.action("approve", domains=domains)
        self.action("report", domains=domains)
        self.assertIn("reported", server.read()["edits"][domains[0]])
        for kind in ("report","revoke","approve"):
            with self.assertRaises(HTTPException):
                self.action(kind, domains=domains)
        with self.assertRaises(HTTPException):
            self.action("draft", domain=domains[0], draft={"subject":"Change","body":"Revised"})


if __name__ == "__main__":
    unittest.main()
