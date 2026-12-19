import csv
import tempfile
import unittest
from pathlib import Path

from vm1.report import LABEL_FIELDS, read_labels, write_labels_template


class OutreachOutcomeLabelTests(unittest.TestCase):
    def test_template_includes_explicit_outreach_funnel_labels(self):
        self.assertTrue({
            "outreach_status", "positive_reply", "meeting_booked",
            "proposal_requested", "project_won",
        }.issubset(set(LABEL_FIELDS)))
        with tempfile.TemporaryDirectory() as tmp:
            path = write_labels_template(tmp, [{"domain": "example.com", "total": 60}])
            with path.open(newline="", encoding="utf-8") as fh:
                row = next(csv.DictReader(fh))
            self.assertEqual(row["domain"], "example.com")
            self.assertEqual(row["positive_reply"], "")
            self.assertEqual(row["project_won"], "")

    def test_outcomes_are_only_read_from_human_filled_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            path.write_text(
                "domain,outreach_status,positive_reply,meeting_booked,proposal_requested,project_won\n"
                "example.com,replied,y,y,n,n\n",
                encoding="utf-8",
            )
            row = read_labels(path)["example.com"]
            self.assertEqual(row["outreach_status"], "replied")
            self.assertEqual(row["positive_reply"], "y")
            self.assertEqual(row["meeting_booked"], "y")
            self.assertEqual(row["proposal_requested"], "n")
            self.assertEqual(row["project_won"], "n")

    def test_unlabelled_outcomes_remain_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_labels_template(tmp, [{"domain": "example.com", "total": 60}])
            row = read_labels(path)["example.com"]
            self.assertEqual(row["positive_reply"], "")
            self.assertEqual(row["meeting_booked"], "")
            self.assertEqual(row["project_won"], "")


if __name__ == "__main__":
    unittest.main()
