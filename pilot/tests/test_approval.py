import json
import tempfile
import unittest
from pathlib import Path

from vm1.approval import (
    LedgerIntegrityError, SuppressionLedger, approve_campaign, assess_recipient,
    verify_approval,
)


def prospect(email="hello@acme.example", domain="acme.example"):
    return {
        "domain": domain,
        "contact_intelligence": {
            "public_business_inboxes": [{
                "email": email, "status": "published_unverified",
                "source_url": f"https://{domain}/contact",
            }]
        },
    }


def labels(email="hello@acme.example"):
    return {
        "email_verified": "y", "verified_email": email,
        "email_verification_source": "Manual confirmation using approved mailbox verification service",
        "contact_route_confirmed": "y", "jurisdiction_cleared": "y",
        "recipient_type_cleared": "y",
    }


def item(email="hello@acme.example", domain="acme.example"):
    return {
        "prospect": prospect(email, domain), "labels": labels(email),
        "subject": "A question about your operations",
        "body": "Hello. I can share a relevant example if useful. If you prefer no further email, reply unsubscribe.",
        "sender_identity": "Denzel Shato <hello@example-sender.com>",
    }


class SuppressionLedgerTests(unittest.TestCase):
    def test_suppression_is_normalized_persistent_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "suppression.jsonl")
            self.assertEqual(ledger.add("HELLO@Acme.example", reason="opt_out",
                                        source="recipient reply", recorded_at="2026-12-19")["status"],
                             "suppressed")
            self.assertTrue(ledger.contains("hello@acme.example"))
            self.assertEqual(ledger.add("hello@acme.example", reason="duplicate",
                                        source="test", recorded_at="2026-12-20")["status"],
                             "already_suppressed")
            self.assertEqual(len(ledger.entries()), 1)

    def test_tampering_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "suppression.jsonl"
            ledger = SuppressionLedger(path)
            ledger.add("hello@acme.example", reason="opt_out",
                       source="reply", recorded_at="2026-12-19")
            row = json.loads(path.read_text())
            row["reason"] = "changed"
            path.write_text(json.dumps(row) + "\n")
            with self.assertRaises(LedgerIntegrityError):
                ledger.contains("hello@acme.example")


class EligibilityTests(unittest.TestCase):
    def test_all_human_gates_and_exact_address_verification_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            ok = assess_recipient(prospect(), labels(), ledger)
            self.assertTrue(ok.eligible, ok.blockers)
            wrong_email = labels("other@acme.example")
            self.assertIn("email_verified_not_human_cleared",
                          assess_recipient(prospect(), wrong_email, ledger).blockers)
            for field in ("contact_route_confirmed", "jurisdiction_cleared", "recipient_type_cleared"):
                bad = labels()
                bad[field] = "n"
                self.assertIn(f"{field}_not_human_cleared",
                              assess_recipient(prospect(), bad, ledger).blockers)

    def test_unverified_published_email_is_not_send_eligible(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            bad = labels()
            bad["email_verified"] = "n"
            self.assertFalse(assess_recipient(prospect(), bad, ledger).eligible)

    def test_suppressed_recipient_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            ledger.add("hello@acme.example", reason="opt_out",
                       source="recipient request", recorded_at="2026-12-19")
            result = assess_recipient(prospect(), labels(), ledger)
            self.assertIn("suppressed", result.blockers)
            self.assertFalse(result.eligible)


class ApprovalTests(unittest.TestCase):
    def test_individual_approval_freezes_exact_message_and_detects_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            record = approve_campaign(
                mode="individual", campaign_id="winter-01", items=[item()],
                suppression=ledger, approved_by="owner", approved_at="2026-12-19T10:00:00Z")
            self.assertEqual(record["status"], "approved_not_sent")
            self.assertTrue(verify_approval(record))
            record["message"]["body"] += " Changed after approval."
            self.assertFalse(verify_approval(record))

    def test_batch_approval_is_atomic_and_detects_any_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            record = approve_campaign(
                mode="batch", campaign_id="winter-01",
                items=[item(), item("sales@beta.example", "beta.example")],
                suppression=ledger, approved_by="owner", approved_at="2026-12-19T10:00:00Z")
            self.assertEqual(record["message_count"], 2)
            self.assertTrue(verify_approval(record))
            record["messages"][1]["subject"] = "Changed"
            self.assertFalse(verify_approval(record))

    def test_one_ineligible_batch_member_rejects_entire_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            bad = item("sales@beta.example", "beta.example")
            bad["labels"]["jurisdiction_cleared"] = "n"
            with self.assertRaises(ValueError):
                approve_campaign(
                    mode="batch", campaign_id="winter-01", items=[item(), bad],
                    suppression=ledger, approved_by="owner", approved_at="2026-12-19T10:00:00Z")

    def test_mode_cannot_be_switched_silently_and_batch_has_no_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            with self.assertRaises(ValueError):
                approve_campaign(mode="individual", campaign_id="c", items=[item(), item("x@b.example", "b.example")],
                                 suppression=ledger, approved_by="owner", approved_at="now")
            with self.assertRaises(ValueError):
                approve_campaign(mode="automatic", campaign_id="c", items=[item()],
                                 suppression=ledger, approved_by="owner", approved_at="now")
            with self.assertRaises(ValueError):
                approve_campaign(mode="batch", campaign_id="c", items=[item(), item()],
                                 suppression=ledger, approved_by="owner", approved_at="now")

    def test_unresolved_placeholders_and_missing_opt_out_block_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SuppressionLedger(Path(tmp) / "s.jsonl")
            bad = item()
            bad["body"] = "Hello {{FIRST_NAME}}. Have a nice day."
            with self.assertRaises(ValueError):
                approve_campaign(mode="individual", campaign_id="c", items=[bad],
                                 suppression=ledger, approved_by="owner", approved_at="now")


if __name__ == "__main__":
    unittest.main()
