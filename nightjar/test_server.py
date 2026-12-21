import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
import server


def example(domain="demo.example"):
    def fill(node):
        if node["type"] == "object":
            return {k: fill(v) if "type" in v else v.get("const", v.get("enum", [None])[0])
                    for k, v in node["properties"].items()}
        if node["type"] == "array":
            return [fill(node["items"])]
        return {"date": "2026-01-01", "email": "owner@" + domain,
                "uri": "https://" + domain}.get(node.get("format"), "Example")
    batch = fill(server.SCHEMA)
    batch["items"][0]["domain"] = domain
    return batch


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = patch.object(server, "DB", Path(tmp.name) / "workspace.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.original = example()
        server.write(dict(rev=0, action=dict(kind="import", batch=self.original)))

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


if __name__ == "__main__":
    unittest.main()
