import json
import unittest

from tests.util import snap
from vm1.operations import research_hints
from vm1.outreach import campaign_policy
from vm1.pageselect import plan_selection, rank_candidates
from vm1.pilot_metrics import scope_check, summarise


class PilotChecks(unittest.TestCase):
    def test_no_denominator_on_outage(self):
        manifest = {"mode": "live", "paid_api_spend_usd": 0, "counts": {"discovered_raw": 0},
                    "discovery_status": [{"status": "blocked"}]}
        metrics = summarise(manifest, [], {"shortlist": [], "counts": {}})
        self.assertEqual(metrics["state"], "source_blocked")
        self.assertIsNone(metrics["reviews_per_100_researched"])

    def test_aggregate_without_contact_data(self):
        company = {"homepage": {"ok": True}, "score": {"disposition": "qualified", "problem_fit": {}},
                   "contact_intelligence": {"public_business_inboxes": [{"email": "office@acme.example"}]},
                   "research_hints": [{"category": "manual_approval", "excerpt": "Private"}]}
        manifest = {"mode": "synthetic_fixture", "paid_api_spend_usd": 0,
                    "counts": {"discovered_raw": 2}, "discovery_status": [{"status": "ok"}]}
        metrics = summarise(manifest, [company, company],
                            {"shortlist": [{"domain": "acme.example"}], "counts": {"review_limit": 1}})
        self.assertEqual(metrics["reviews_per_100_researched"], 50)
        self.assertEqual(metrics["review_cap_excluded"], 1)
        self.assertEqual(metrics["research_only_hints"]["manual_approval"], 2)
        self.assertNotIn("acme", json.dumps(metrics))
        self.assertNotIn("Private", json.dumps(metrics))

    def test_prioritise_contacts_and_booking_within_budget(self):
        root = "https://site.example/"
        links = [(root + slug, slug) for slug in ("about", "team", "services", "book", "work", "contact")]
        policy = campaign_policy().page_selection
        chosen = plan_selection(rank_candidates(links, root, policy), 4, policy)
        self.assertEqual(len(chosen), 4)
        self.assertTrue({root+"contact", root+"book"} <= {s.url for s in chosen})

    def test_manual_alone_does_not_establish_impact(self):
        signal = {"id": "a", "value": "manual_data_handling",
                  "excerpt": "We manually process 50 requests a day."}
        self.assertEqual(scope_check([signal])["basis"], "workflow_only")
        signal["excerpt"] = "We spend hours on data entry."
        self.assertEqual(scope_check([signal])["consequence_evidence_ids"], ["a"])
        self.assertEqual(scope_check([signal])["budget"], "unknown")

    def hints(self, body, path="faq", host="acme.example"):
        return research_hints("acme.example", [snap(body, f"https://{host}/{path}", False)])

    def test_hints_are_contextual_and_review_only(self):
        for sentence, category in [
            ("Our online shop isn't linked to our inventory.", "inventory_disconnect"),
            ("We cannot return all calls during peak hours.", "intake_overload"),
            ("We manually review all appointments.", "manual_approval"),
        ]:
            html = f"<p>{sentence}</p>"
            result = self.hints(html)[0]
            self.assertEqual(result["category"], category)
            self.assertEqual(result["status"], "needs_current_evidence")
            self.assertEqual(result["excerpt"], sentence)
            self.assertFalse(self.hints(html, "blog/news"))
            self.assertFalse(self.hints(html, "customer-stories"))
            self.assertFalse(self.hints(html, host="unrelated.example"))
            self.assertFalse(self.hints(f"<blockquote>{sentence}</blockquote>"))

    def test_support_page_and_no_contact_in_excerpt(self):
        result = self.hints("<p>Our website is not linked to our inventory. Email info@acme.example.</p>",
                            "pages/customer-service")
        self.assertEqual(result[0]["category"], "inventory_disconnect")
        self.assertNotIn("@", result[0]["excerpt"])
        self.assertFalse(self.hints("<p>We manually review each one.</p>"))
        self.assertFalse(self.hints("<p>We cannot return all calls. This issue is resolved.</p>"))
