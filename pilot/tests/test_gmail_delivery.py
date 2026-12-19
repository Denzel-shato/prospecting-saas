import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from vm1.approval import SuppressionLedger, approve_campaign
from vm1.gmail_delivery import (
    DeliveryLedger, DeliveryReplayError, GmailConfig, GmailDeliveryError, send_approved,
)

SENDER = "Denzel Shato <denzelshato.business@gmail.com>"
REPLY_TO = "hello@denzelshato.com"


def make_item(email="hello@acme.example", domain="acme.example"):
    return {
        "prospect": {
            "domain": domain,
            "contact_intelligence": {"public_business_inboxes": [{
                "email": email, "status": "published_unverified",
                "source_url": f"https://{domain}/contact",
            }]},
        },
        "labels": {
            "email_verified": "y", "verified_email": email,
            "email_verification_source": "Human checked",
            "contact_route_confirmed": "y", "jurisdiction_cleared": "y",
            "recipient_type_cleared": "y",
        },
        "subject": "A question about your operations",
        "body": "Hello. If you prefer no further email, reply unsubscribe.",
        "sender_identity": SENDER,
        "reply_to": REPLY_TO,
    }


def make_approval(ledger, items=None):
    return approve_campaign(
        mode="batch" if items and len(items) > 1 else "individual",
        campaign_id="test-campaign", items=items or [make_item()],
        suppression=ledger, approved_by="owner",
        approved_at="2026-12-19T12:00:00Z",
    )


class GmailDeliveryTests(unittest.TestCase):
    def config(self, db):
        return GmailConfig(
            client_id="test-client", client_secret="test-secret", refresh_token="test-refresh",
            sender_email="denzelshato.business@gmail.com", reply_to=REPLY_TO,
            daily_limit=20, per_run_limit=10, database_path=str(db),
        )

    def test_individual_approved_message_sends_and_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            approval = make_approval(suppression)
            calls = []
            result = send_approved(
                approval, self.config(root / "delivery.db"), suppression,
                ledger=DeliveryLedger(root / "delivery.db"),
                now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
                token_provider=lambda cfg: "fake-token",
                sender=lambda cfg, token, message: calls.append((token, message)) or "gmail-id-1",
            )
            self.assertEqual(result["status"], "sent")
            self.assertEqual(result["sent_count"], 1)
            self.assertEqual(calls[0][0], "fake-token")
            self.assertEqual(calls[0][1]["reply_to"], REPLY_TO)

    def test_approval_cannot_be_replayed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            approval = make_approval(suppression)
            ledger = DeliveryLedger(root / "delivery.db")
            kwargs = dict(token_provider=lambda cfg: "token",
                          sender=lambda cfg, token, message: "gmail-id")
            send_approved(approval, self.config(root / "delivery.db"), suppression,
                          ledger=ledger, **kwargs)
            with self.assertRaises(DeliveryReplayError):
                send_approved(approval, self.config(root / "delivery.db"), suppression,
                              ledger=ledger, **kwargs)

    def test_new_suppression_blocks_before_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            approval = make_approval(suppression)
            suppression.add("hello@acme.example", reason="opt_out",
                             source="recipient reply", recorded_at="2026-12-19")
            called = []
            with self.assertRaises(GmailDeliveryError):
                send_approved(approval, self.config(root / "delivery.db"), suppression,
                              token_provider=lambda cfg: "token",
                              sender=lambda *args: called.append(True))
            self.assertEqual(called, [])

    def test_daily_limit_blocks_entire_batch_before_first_send(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            items = [make_item(), make_item("sales@beta.example", "beta.example")]
            approval = make_approval(suppression, items)
            config = self.config(root / "delivery.db")
            config = GmailConfig(**{**config.__dict__, "daily_limit": 1})
            called = []
            with self.assertRaises(GmailDeliveryError):
                send_approved(approval, config, suppression,
                              sender=lambda *args: called.append(True),
                              token_provider=lambda cfg: "token")
            self.assertEqual(called, [])

    def test_wrong_sender_or_reply_to_blocks_before_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            approval = make_approval(suppression)
            config = self.config(root / "delivery.db")
            wrong = GmailConfig(**{**config.__dict__, "sender_email": "other@gmail.com"})
            with self.assertRaises(GmailDeliveryError):
                send_approved(approval, wrong, suppression,
                              sender=lambda *args: "id", token_provider=lambda cfg: "token")

    def test_batch_partial_result_does_not_repeat_sent_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suppression = SuppressionLedger(root / "suppression.jsonl")
            items = [make_item(), make_item("sales@beta.example", "beta.example")]
            approval = make_approval(suppression, items)
            calls = []
            def send(cfg, token, message):
                calls.append(message["recipient"])
                if len(calls) == 2:
                    raise TimeoutError("simulated uncertain outcome")
                return "gmail-id-1"
            result = send_approved(
                approval, self.config(root / "delivery.db"), suppression,
                sender=send, token_provider=lambda cfg: "token")
            self.assertEqual(result["status"], "partially_sent")
            self.assertEqual(result["sent_count"], 1)
            self.assertEqual(result["failed_or_uncertain_count"], 1)
            self.assertEqual(calls, ["hello@acme.example", "sales@beta.example"])


if __name__ == "__main__":
    unittest.main()
