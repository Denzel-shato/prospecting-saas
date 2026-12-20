import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from vm1.approval import SuppressionLedger
from vm1.delivery_queue import Queue
from vm1.fixture import build_synthetic
from vm1.gmail_delivery import GmailConfig
from vm1.outreach import CTA, campaign_policy, main, prepare, shortlist
from vm1.pipeline import RunConfig, run_pipeline

HTML = """<html><body><main>
<p>We are a family owned plumbing company based in Austin, Texas, United States.</p>
<p>Our licensed and insured team provides emergency plumbing repairs and free estimates.</p>
<p>We offer plumbing services and drain cleaning in Austin and surrounding areas.</p>
<p>Request a quote or book an appointment today.</p>
<p>We manually enter each repair request into our scheduling tool.</p>
<p>Our systems do not sync booking details.</p>
<p>Contact operations@birch.example for more information.</p>
</main></body></html>"""
EMAIL = "operations@birch.example"
DUE = "2027-01-07T10:00:00+02:00"


def fixture(root):
    world = {"candidates": [{"name": "Birch Plumbing", "url": "https://birch.example/"}],
             "hosts": {"birch.example": {"pages": {"/": {"file": "home.html"}}}}}
    (root / "world.json").write_text(json.dumps(world))
    (root / "home.html").write_text(HTML)
    return build_synthetic(root / "world.json")


class OutreachTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = SuppressionLedger(self.root / "suppression.jsonl")
        self.ledger.path.touch()
        cfg = RunConfig(campaign_policy(), self.root, mode="synthetic_fixture", draft_count=0)
        result = run_pipeline(cfg, *fixture(self.root))
        self.assertEqual(result["manifest"]["paid_api_spend_usd"], 0)
        self.c = result["companies"][0]
        self.review = shortlist([self.c], 1)["reviews"][0]

    def clear(self):
        self.review.update(scope_supports_floor=True, evidence_confirmed_current=True)
        self.review["item"]["labels"].update(email_verified="y", verified_email=EMAIL,
            email_verification_source="fixture", contact_route_confirmed="y",
            jurisdiction_cleared="y", recipient_type_cleared="y")

    def test_pipeline_to_review_without_approval(self):
        body = self.review["item"]["body"]
        self.assertIn("We manually enter each repair request", body)
        self.assertIn("gap between your systems", body)
        self.assertIn(CTA, body)
        self.assertNotIn("$", body)
        self.assertIn("unsubscribe", body)
        self.assertFalse(any(self.review["item"]["labels"].values()))
        with self.assertRaises(ValueError):
            prepare([self.review], "demo", DUE, self.ledger)
        self.clear()
        draft = prepare([self.review], "demo", DUE, self.ledger)
        queue = Queue(GmailConfig("dummy", "dummy", "denzelshato.business@gmail.com",
                                  "hello@denzelshato.com", database_path=str(self.root / "db")))
        self.assertEqual(queue.review(draft)["messages"][0]["recipient"], EMAIL)
        self.assertEqual(queue.listing(), [])

    def test_dedup_exclusion_and_opt_out(self):
        self.assertEqual(len(shortlist([self.c, self.c], 10)["reviews"]), 1)
        self.assertFalse(shortlist([self.c], 10, {"birch.example"})["reviews"])
        self.assertFalse(shortlist([self.c], 10, suppressed={EMAIL})["reviews"])
        self.clear()
        self.ledger.add(EMAIL, reason="opt_out", source="reply", recorded_at="today")
        with self.assertRaises(ValueError):
            prepare([self.review], "demo", DUE, self.ledger)

    def test_reject_weak_unverified_or_changed_evidence(self):
        for key, val in (("tier", "weak"), ("verified_evidence_ids", [])):
            self.assertFalse(shortlist([{**self.c, key: val}], 1)["reviews"])
        for ev in self.c["evidence"]:
            ev["excerpt"] = "We manually process 300 invoices."
        self.assertFalse(shortlist([self.c], 1)["reviews"])

    def test_no_third_party_contact_or_unproven_mailbox(self):
        route = self.c["contact_intelligence"]["public_business_inboxes"][0]
        for changes in (dict(source_url="https://other.example/"), dict(email="john@birch.example"),
                        dict(published_on_first_party_site=False), dict(email="info@other.example")):
            company = deepcopy(self.c)
            company["contact_intelligence"]["public_business_inboxes"] = [{**route, **changes}]
            self.assertFalse(shortlist([company], 1)["reviews"])

    def test_late_label_and_missing_ledger_checks(self):
        self.clear()
        self.review["item"]["labels"]["email_verified"] = ""
        with self.assertRaises(ValueError):
            prepare([self.review], "demo", DUE, self.ledger)
        self.clear()
        self.ledger.path.unlink()
        with self.assertRaises(ValueError):
            prepare([self.review], "demo", DUE, self.ledger)

    def test_excluded_before_research(self):
        adapters, fetcher = fixture(self.root)
        cfg = RunConfig(campaign_policy(), self.root / "second", mode="synthetic_fixture",
                        draft_count=0, excluded_domains=frozenset({"birch.example"}))
        result = run_pipeline(cfg, adapters, fetcher)
        self.assertFalse(fetcher.log)
        self.assertFalse(result["companies"])

    def test_batch_preserves_individual_messages_and_blocks_duplicates(self):
        self.clear()
        other = deepcopy(self.review)
        with self.assertRaises(ValueError):
            prepare([self.review, other], "demo", DUE, self.ledger)
        other = json.loads(json.dumps(other).replace("birch.example", "elm.example"))
        draft = prepare([self.review, other], "demo", DUE, self.ledger)
        self.assertEqual(draft["mode"], "batch")
        self.assertIn("elm.example", draft["items"][1]["body"])

    def test_cli_writes_private_review_and_index(self):
        adapters, fetcher = fixture(self.root)
        policy = campaign_policy()
        with patch("vm1.outreach.ROOT", self.root), patch("vm1.outreach.campaign_policy", return_value=policy), \
                patch("vm1.outreach.build_adapters", return_value=adapters), \
                patch("vm1.outreach.PoliteFetcher", return_value=fetcher), \
                patch("vm1.outreach.os.umask"), patch("sys.argv", ["outreach", "discover"]):
            main()
        index = next(self.root.glob("runs/*/outreach/index.json"))
        entry = json.loads(index.read_text())["shortlist"][0]
        self.assertEqual(json.loads((index.parent / entry["file"]).read_text())["status"], "UNSENT_DRAFT")
