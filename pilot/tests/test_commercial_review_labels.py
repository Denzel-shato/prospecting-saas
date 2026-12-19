"""Commercial opportunity review-label reporting tests."""
import csv
import tempfile
import unittest
from pathlib import Path

from vm1.report import LABEL_FIELDS, compute_metrics, read_labels, write_labels_template


class CommercialReviewLabelTests(unittest.TestCase):
    def test_template_adds_explicit_human_commercial_review_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_labels_template(tmp, [{"domain": "example.com", "total": 50}])
            with path.open(newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(rows[0]["domain"], "example.com")
            for field in ("problem_confirmed", "solution_fit", "commercial_target_fit",
                          "value_band", "buyer_access_confirmed", "urgency_confirmed"):
                self.assertIn(field, LABEL_FIELDS)
                self.assertEqual(rows[0][field], "")

    def test_labels_are_read_as_human_supplied_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            path.write_text(
                "domain,relevant,us_based,decision_maker_correct,problem_confirmed,solution_fit,"
                "commercial_target_fit,value_band,buyer_access_confirmed,urgency_confirmed,notes\n"
                "example.com,y,y,y,y,y,y,10000_plus,y,n,Customer confirmed during call\n",
                encoding="utf-8",
            )
            label = read_labels(path)["example.com"]
            self.assertEqual(label["commercial_target_fit"], "y")
            self.assertEqual(label["value_band"], "10000_plus")
            self.assertEqual(label["urgency_confirmed"], "n")

    def test_metrics_never_count_unlabeled_opportunities_as_commercially_qualified(self):
        run = {
            "companies": [
                {"domain": "one.example", "total": 50, "tier": "possible", "homepage": {"ok": True},
                 "secondary": [], "secondary_links_found": 0, "score": {"hard_exclusions": [],
                 "disposition": "qualified", "opportunity": {"scope_class": "multi_workstream_system"}},
                 "decision_makers": [], "dropped_unverifiable_evidence": 0, "evidence": []},
                {"domain": "two.example", "total": 30, "tier": "weak", "homepage": {"ok": True},
                 "secondary": [], "secondary_links_found": 0, "score": {"hard_exclusions": [],
                 "disposition": "manual_review", "opportunity": {"scope_class": "unknown"}},
                 "decision_makers": [], "dropped_unverifiable_evidence": 0, "evidence": []},
            ],
            "manifest": {"counts": {"discovered_raw": 2, "after_dedup_pool": 2}, "mode": "live"},
            "drafts": [], "rejected": [],
        }
        m = compute_metrics(run, {})
        self.assertEqual(m["opportunity_hypotheses"], 1)
        self.assertEqual(m["multi_workstream_hypotheses"], 1)
        self.assertEqual(m["commercial_fit_labeled"], 0)
        self.assertEqual(m["commercial_fit_yes"], 0)
        self.assertEqual(dict(m["value_band_counts"]), {})


if __name__ == "__main__":
    unittest.main()
