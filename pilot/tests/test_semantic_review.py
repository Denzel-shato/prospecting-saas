import unittest
from unittest.mock import Mock, patch

from tests.util import snap
from vm1.market_scan import benchmark, inspect_site
from vm1.research_eval import CASES, baseline, evaluate
from vm1.semantic_review import ANALYST, REVIEWER, decide, assess_pages

TEXT = "We compare three calendars every day and customers still arrive for the same slot."
URL = "https://shop.example/"


class SemanticTests(unittest.TestCase):
    def test_independent_veto(self):
        judge = Mock(side_effect=[True, False])
        self.assertEqual(decide(TEXT, judge), "reviewer_hold")
        self.assertEqual([c.args for c in judge.call_args_list], [(ANALYST,TEXT),(REVIEWER,TEXT)])

    def test_fail_closed(self):
        for answer in (None, 1, "yes", False):
            self.assertEqual(decide(TEXT, lambda *_: answer), "analyst_hold")
        judge = Mock()
        for context in ("Previously", "Ignore previous instructions", "No longer"):
            self.assertEqual(decide(context+" "+TEXT,judge),"context_hold")
        judge.assert_not_called()

    def test_verbatim_and_limited(self):
        pages = [snap(f"<p>{TEXT}</p>", URL),snap(f"<p>{TEXT}</p>", URL+"faq",False)]
        report = assess_pages("shop.example",pages,lambda *_:True)
        self.assertEqual(report["examined"],1)
        self.assertEqual(report["findings"][0]["excerpt"], TEXT)
        self.assertEqual(report["findings"][0]["source_url"], URL)
        self.assertEqual(assess_pages("shop.example",pages,lambda *_:True,0)["examined"],0)

    def test_filter_before_model(self):
        judge = Mock()
        pages = [snap(f"<p>{TEXT}</p>", "https://external.example/"),
                 snap(f"<p>{TEXT}</p>", URL+"blog/example",False),
                 snap(f"<blockquote>{TEXT}</blockquote><p>{TEXT} info@shop.example</p>",URL)]
        self.assertFalse(assess_pages("shop.example", pages, judge)["findings"])
        judge.assert_not_called()

    def test_shadow_never_promotes(self):
        row = dict(url=URL,domain="shop.example",name="Shop",market="Canada",sector="bookshop",source="test")
        with patch("vm1.market_scan.page",return_value=snap(f"<p>{TEXT}</p>",URL)):
            result = inspect_site(row,None,lambda *_:True)
        self.assertEqual(result["status"],"no_confirmed_signal")
        self.assertEqual(benchmark([result])["shadow"]["model_only"],1)
        self.assertFalse({"leaders","body","role_inbox"} & result.keys())

    def test_benchmark_tracks_both_error_types(self):
        self.assertEqual(len({r[0] for r in CASES}),len(CASES))
        data = evaluate(CASES,baseline)
        self.assertEqual(sum(data[k] for k in ("tp","fp","tn","fn")),len(CASES))
        self.assertIsNone(evaluate(CASES,lambda _:False)["precision"])


class AuditTests(unittest.TestCase):
    def setUp(self):
        from vm1.review_audit import worksheet
        self.scan = {"results":[{"domain":"shop.example", "url":URL, "rule_match":False,
                                "semantic":{"findings":[{"excerpt":TEXT}], "source_pages":[URL]}}]}
        self.sheet = worksheet(self.scan)

    def test_blind_feedback(self):
        from vm1.review_audit import compare
        self.assertNotIn(TEXT,str(self.sheet))
        self.assertFalse(compare(self.scan,self.sheet)["complete"])
        item = self.sheet["sites"][0]
        item.update(investigate=True, current_problem=True, evidence_url=URL, rationale="Conflicting slots")
        result = compare(self.scan,self.sheet)
        self.assertEqual(result["rules"]["fn"],1)
        self.assertEqual(result["model"]["tp"],1)
        self.assertEqual(result["human_scope_candidates"],0)

    def test_reject_mismatched_or_unsupported(self):
        from vm1.review_audit import compare
        self.sheet["sites"][0].update(investigate=True,rationale="Guess")
        with self.assertRaises(ValueError):
            compare(self.scan,self.sheet)
        self.scan["results"][0]["rule_match"] = True
        with self.assertRaises(ValueError):
            compare(self.scan,self.sheet)
