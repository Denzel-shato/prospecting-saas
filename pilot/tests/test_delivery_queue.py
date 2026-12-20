import json
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import gmail_oauth_setup
from tests.test_gmail_delivery import make_item, make_approval, REPLY_TO
from vm1.approval import LedgerIntegrityError
from vm1.delivery_queue import Queue
from vm1.gmail_delivery import GmailConfig, GmailDeliveryError, DeliveryReplayError, send_approved


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = GmailConfig("client", "refresh", "denzelshato.business@gmail.com",
                                  REPLY_TO, database_path=str(self.root / "db"))
        self.q = Queue(self.config)
        self.q.suppression.path.touch()
        self.draft = dict(mode="individual", campaign_id="test-campaign",
                          due_at="2026-01-01T12:00:00+02:00", items=[make_item()])
        self.calls = []
        self.transport = dict(token_provider=lambda c: "token",
                              sender=lambda *args: self.calls.append(True) or "id")
        self.now = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)

    def approve(self):
        return self.q.approve(self.draft, self.q.review(self.draft)["review_hash"], "owner")["id"]

    def test_restart_preview_schedule_and_replay(self):
        job = self.approve()
        q = Queue(self.config)
        self.assertTrue(q.run(job, now=self.now)["preview"])
        with self.assertRaises(ValueError):
            q.run(job, live=True, now=self.now.replace(hour=9), **self.transport)
        self.assertFalse(self.calls)
        q.run(job, live=True, now=self.now, **self.transport)
        self.assertEqual(q.listing()[0]["gmail_message_id"], "id")
        with self.assertRaises(ValueError):
            q.run(job, live=True, now=self.now, **self.transport)
        self.assertEqual(len(self.calls), 1)

    def test_change_after_review_and_cancel(self):
        fingerprint = self.q.review(self.draft)["review_hash"]
        self.draft["items"][0]["subject"] = "Changed"
        with self.assertRaises(ValueError):
            self.q.approve(self.draft, fingerprint, "owner")
        job = self.approve()
        self.q.cancel(job)
        with self.assertRaises(ValueError):
            self.q.run(job, live=True, **self.transport)
        self.approve()

    def test_duplicate_rolls_back_entire_batch(self):
        self.approve()
        self.draft["mode"] = "batch"
        self.draft["items"].insert(0, make_item("a@beta.example", "beta.example"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.approve()
        self.assertEqual(len(self.q.listing()), 1)

    def test_missing_or_new_suppression_blocks_batch(self):
        self.draft["mode"] = "batch"
        self.draft["items"].append(make_item("a@beta.example", "beta.example"))
        job = self.approve()
        self.q.suppression.add("a@beta.example", reason="stop", source="reply", recorded_at="today")
        with self.assertRaises(ValueError):
            self.q.run(job, live=True, now=self.now, **self.transport)
        self.q.suppression.path.unlink()
        with self.assertRaises(LedgerIntegrityError):
            self.q.run(job, live=True, now=self.now, **self.transport)
        self.assertFalse(self.calls)

    def test_auth_failure_preserves_queue(self):
        job = self.approve()
        def failed(config):
            raise GmailDeliveryError("authentication failed")
        with self.assertRaises(GmailDeliveryError):
            self.q.run(job, live=True, now=self.now, token_provider=failed)
        self.assertEqual(self.q.listing()[0]["status"], "queued")
        self.assertIsNone(self.q.listing()[0]["outcome"])

    def test_uncertain_result_holds_and_counts(self):
        job = self.approve()
        def timeout(*args):
            raise TimeoutError("sensitive")
        self.transport["sender"] = timeout
        result = self.q.run(job, live=True, now=self.now, **self.transport)
        self.assertNotIn("sensitive", str(result))
        self.assertEqual(self.q.listing()[0]["outcome"], "outcome_unknown")
        self.assertEqual(self.q.ledger.capacity_used(self.now), 1)
        with self.assertRaises(ValueError):
            self.q.run(job, live=True, now=self.now, **self.transport)

    def test_regrouping_cannot_replay(self):
        self.q.run(self.approve(), live=True, now=self.now, **self.transport)
        batch = make_approval(self.q.suppression, [make_item(), make_item("a@beta.example", "beta.example")])
        with self.assertRaises(DeliveryReplayError):
            send_approved(batch, self.config, self.q.suppression, **self.transport)
        self.assertEqual(len(self.calls), 1)

    def test_atomic_limit(self):
        def claim(key):
            try:
                self.q.ledger.claim(key, "campaign", key, self.now, 1)
                return True
            except GmailDeliveryError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(claim, ["first", "second"])), 1)

    def test_sync_only_matching_client(self):
        env = self.root / ".env"
        client = self.root / "client.json"
        client.write_text(json.dumps({"installed": {"client_id": "client", "client_secret": "fake"}}))
        env.write_text("GMAIL_CLIENT_ID=wrong\n")
        with patch.object(sys, "argv", ["setup", "--sync-secret", "--env", str(env),
                                        "--client-json", str(client)]):
            with self.assertRaises(SystemExit):
                gmail_oauth_setup.main()
            self.assertEqual(env.read_text(), "GMAIL_CLIENT_ID=wrong\n")
            env.write_text("GMAIL_CLIENT_ID=client\nGMAIL_REFRESH_TOKEN=token\n")
            gmail_oauth_setup.main()
            self.assertIn("GMAIL_REFRESH_TOKEN=token\nGMAIL_CLIENT_SECRET=fake", env.read_text())
            self.assertEqual(env.stat().st_mode & 0o777, 0o600)
