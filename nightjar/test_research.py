import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
import server
import delivery
import research
from test_server import example, review_communication


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server,"DB",self.root/"app.db"))
        self.enterContext(patch.object(research,"DOWNLOADS",self.root))
        q = delivery.Queue(delivery.GmailConfig("fake","fake",delivery.OWNER,"hello@example.org",
                                                database_path=self.root/"delivery.db"))
        q.suppression.path.touch()
        self.q = self.enterContext(patch.object(server,"QUEUE",q))
        self.batch = example("alpha.example")
        self.batch["items"] += example("beta.example")["items"]

    def save(self,kind,**fields):
        return server.write(dict(rev=server.read()["rev"],action=dict(kind=kind,**fields)))

    def preview(self):
        return server.preview_intake({"batch":self.batch})["rows"]

    def test_preview_only_and_mixed_import(self):
        self.save("history",values=["HTTPS://WWW.Alpha.example/contact","alpha.example"])
        self.assertEqual(self.preview()[0]["reason"],"Prior contact")
        self.assertFalse(self.preview()[1]["reason"])
        self.assertEqual(server.read()["batches"],[])
        with self.assertRaises(HTTPException):
            self.save("import",batch=self.batch)
        self.batch["items"].pop(0)
        state=self.save("import",batch=self.batch)
        self.assertEqual(len(state["edits"]),1)
        self.assertEqual(self.q.listing(),[])
        self.assertEqual(self.preview()[0]["reason"],"Batch ID already used")

    def test_duplicate_route_within_batch(self):
        self.batch["items"][1]["contact"]["email"]="OWNER@ALPHA.EXAMPLE"
        self.assertEqual(self.preview()[1]["reason"],"Repeated in file")

    def test_identical_rows_do_not_hide_usable_items(self):
        self.batch["items"].append(self.batch["items"][0])
        self.assertEqual([r["reason"] for r in self.preview()],[None,None,"Repeated in file"])

    def test_history_rollback(self):
        with self.assertRaises(HTTPException):
            self.save("history",values=["beta.example","not a domain"])
        self.assertEqual(server.read()["prior"],[])

    def test_post_preview_suppression_and_ledger(self):
        self.assertFalse(self.preview()[0]["reason"])
        self.q.suppression.add("owner@alpha.example",reason="opt_out",source="test",recorded_at="today")
        self.q.ledger.claim("key","pilot","owner@beta.example",delivery.now())
        self.assertEqual([r["reason"] for r in self.preview()],["Opted out","Already attempted or queued"])
        with self.assertRaises(HTTPException):
            self.save("import",batch=self.batch)

    def test_history_after_approval(self):
        self.save("import",batch=self.batch)
        review_communication(self.save,self.batch,"alpha.example")
        self.save("review",domains=["alpha.example"],stage="shortlist")
        self.save("approve",domains=["alpha.example"])
        state=self.save("history",values=["OWNER@ALPHA.EXAMPLE"])
        self.assertEqual(state["edits"]["alpha.example"],
                         {"stage":"hold","communication":"ready","draft":self.batch["items"][0]["draft"]})
        with self.assertRaises(HTTPException):
            self.save("review",domains=["alpha.example"],stage="shortlist")

    def test_no_action_fields_or_fabricated_approval(self):
        self.batch["items"][0]["approved"]=True
        with self.assertRaises(HTTPException):
            self.preview()

    def test_priority_only_one_and_direct(self):
        a,b=self.batch["items"]
        a["priority_reason"]="Concrete first-party evidence, direct contact and urgency."
        a["stage"]="review"
        a["contact"]["route"]="direct"
        self.preview()
        b.update(priority_reason=a["priority_reason"],stage="review")
        b["contact"]["route"]="direct"
        with self.assertRaises(HTTPException):
            self.preview()
        del a["priority_reason"]
        b["stage"]="hold"
        with self.assertRaises(HTTPException):
            self.preview()

    def test_downloads_are_scoped(self):
        (self.root/"prospects-01.json").write_text(json.dumps(self.batch))
        (self.root/"secret.json").write_text("{}")
        (self.root/"prospects-02.json").symlink_to(self.root/"secret.json")
        self.assertEqual(research.downloads(),["prospects-01.json"])
        self.assertEqual(research.read_download("prospects-01.json"),self.batch)
        for name in ("../prospects-01.json","secret.json","prospects-02.json"):
            with self.assertRaises(HTTPException):
                research.read_download(name)

    def test_missing_ledger_fails_closed(self):
        self.q.suppression.path.unlink()
        with self.assertRaises(HTTPException):
            self.preview()

    def test_prompt_exclusions_fresh_history_and_ledger(self):
        self.save("import",batch=self.batch)
        review_communication(self.save,self.batch,"alpha.example")
        self.save("review",domains=["alpha.example"],stage="shortlist")
        self.save("approve",domains=["alpha.example"])
        self.save("report",domains=["alpha.example"])
        self.save("history",values=["prior.example","person@earlier.example"])
        self.q.suppression.add("owner@optout.example",reason="opt_out",source="test",recorded_at="today")
        self.q.ledger.claim("prompt-key","pilot","owner@attempt.example",delivery.now())
        result=server.research_exclusions()
        self.assertEqual(result["sent"],1)
        self.assertEqual(result["domains"],["alpha.example","beta.example","prior.example"])
        self.assertIn("person@earlier.example",result["emails"])
        self.assertIn("owner@optout.example",result["emails"])
        self.assertIn("owner@attempt.example",result["emails"])
        self.assertTrue(result["ledger"])
        # Communication exclusions must contain actual prior contacts only,
        # never the other prospect merely because it is in the workspace.
        self.assertEqual(result["communication_history"]["domains"],["alpha.example","prior.example"])
        self.assertEqual(result["communication_history"]["emails"],
                         ["owner@alpha.example","owner@attempt.example","person@earlier.example"])
        self.assertEqual(result["communication_history"]["opted_out_emails"],["owner@optout.example"])
        self.assertEqual(result["workspace_domains"],["alpha.example","beta.example"])
        with patch.object(server,"QUEUE",None):
            result=server.research_exclusions()
            self.assertFalse(result["ledger"])
            self.assertIn("person@earlier.example",result["emails"])
            self.assertIn("alpha.example",result["domains"])

    def test_research_fifty_batch_capacity(self):
        self.batch["items"]=[example(f"team-{i}.example")["items"][0] for i in range(50)]
        self.assertEqual(len(self.preview()),50)
        self.batch["items"].append(example("extra.example")["items"][0])
        with self.assertRaises(HTTPException):
            self.preview()
        self.batch["items"].pop()
        result=self.save("import",batch=self.batch)
        self.assertEqual(len(result["batches"][0]["items"]),50)

    def csv_text(self, batch=None):
        batch = self.batch if batch is None else batch
        columns = json.loads((Path(research.__file__).parent / "src/research-csv-columns.json").read_text())
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(columns)
        for item in batch["items"]:
            row = []
            for key in columns:
                if key in batch:
                    value = batch[key]
                elif "." in key:
                    group, field = key.split(".", 1)
                    value = item[group][field]
                else:
                    value = item.get(key, "")
                row.append(value)
            writer.writerow(row)
        return stream.getvalue()

    def test_csv_roundtrip_and_no_delivery(self):
        self.batch["items"][0]["draft"]["body"] = 'Hello, “team”\nA "quoted" line.\nRegards'
        raw = "\ufeff" + self.csv_text()
        result = server.preview_intake({"csv": raw})
        self.assertEqual(result["batch"], self.batch)
        self.assertEqual(server.read()["batches"], [])
        state = self.save("import", batch=result["batch"])
        self.assertEqual(state["batches"], [self.batch])
        self.assertEqual(self.q.listing(), [])
        self.assertTrue(all(not edit.get("approved") for edit in state["edits"].values()))

    def test_csv_bad_header_empty_and_malformed(self):
        raw = self.csv_text()
        for invalid in ("wrong,header\n", raw.splitlines()[0]+"\n",
                        raw.splitlines()[0]+'\n"unterminated', raw+"extra\n"):
            with self.subTest(raw=invalid[:40]), self.assertRaises(HTTPException):
                server.preview_intake({"csv": invalid})

    def test_csv_shared_route_and_capacity(self):
        self.batch["items"][0]["contact"]["route"] = "shared"
        shared = server.preview_intake({"csv": self.csv_text()})
        self.assertEqual(shared["rows"][0]["reason"],
                         "Approved prospects require a published direct contact")
        self.batch["items"] = [example(f"csv-{i}.example")["items"][0] for i in range(50)]
        self.assertEqual(len(server.preview_intake({"csv": self.csv_text()})["rows"]), 50)
        self.batch["items"].append(example("extra.example")["items"][0])
        with self.assertRaises(HTTPException):
            server.preview_intake({"csv": self.csv_text()})

    def test_csv_exclusions_and_recheck(self):
        self.save("history", values=["alpha.example"])
        result = server.preview_intake({"csv": self.csv_text()})
        self.assertEqual(result["rows"][0]["reason"], "Prior contact")
        result["batch"]["items"].pop(0)
        self.q.suppression.add("owner@beta.example", reason="opt_out", source="test", recorded_at="today")
        with self.assertRaises(HTTPException):
            self.save("import", batch=result["batch"])
        self.assertEqual(server.read()["batches"], [])

    def test_csv_download_and_metadata(self):
        raw = self.csv_text()
        (self.root/"prospects-03.csv").write_text(raw, encoding="utf-8")
        self.assertIn("prospects-03.csv", research.downloads())
        self.assertEqual(research.read_download("prospects-03.csv"), self.batch)
        rows = list(csv.reader(io.StringIO(raw)))
        rows[2][1] = "different-batch"
        stream = io.StringIO()
        csv.writer(stream).writerows(rows)
        with self.assertRaises(HTTPException):
            server.preview_intake({"csv": stream.getvalue()})
