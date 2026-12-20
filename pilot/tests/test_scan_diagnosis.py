import json
import unittest
from unittest.mock import patch, Mock

from tests.test_commercial_scan import GAP, ISSUE, hit, judge
from tests.util import snap
from vm1.commercial_scan import run, shortlist, verify, exclusion
from vm1.scan_metrics import ObservedFetcher
from vm1.semantic_review import ANALYST


class DiagnosisTests(unittest.TestCase):
    @patch("vm1.commercial_scan.page")
    @patch("vm1.commercial_scan.search")
    def test_summary_counts_overlapping_holds_once(self, search, page):
        search.return_value = ([hit(text=GAP), hit(text=GAP), hit("excluded")], [])
        page.return_value = snap("<p>"+GAP+"</p>",hit()["url"],False)
        result = run(lambda prompt, text: prompt == ANALYST or "merely" in prompt,
                     None, {"excluded.example"}, 5, 5)
        counts = result["summary"]["diagnostics"]
        self.assertEqual(counts["input.prior_domain"], 1)
        self.assertEqual(counts["input.eligible"], 2)
        self.assertEqual(counts["eligible_domains"], 1)
        self.assertEqual(counts["selected.both"], 1)
        self.assertEqual(counts["decision.impact_not_recognised+policy_or_capacity+reviewer_hold"], 1)
        self.assertEqual(result["summary"]["priorities"], {"hold":1})
        self.assertNotIn("pine",json.dumps(result["summary"]))
        self.assertNotIn(GAP,json.dumps(result["summary"]))

    @patch("vm1.fetch.PoliteFetcher.fetch")
    @patch("vm1.commercial_scan.search")
    def test_fetch_errors_are_coarse(self, search, fetch):
        search.return_value = ([hit(), hit("ash")], [])
        fetch.side_effect = [Mock(ok=False,error=e) for e in
                             ("robots: robots_unreachable private", "http_404")]
        stats = run(judge, ObservedFetcher(), set(), 2, 2)["summary"]["diagnostics"]
        self.assertEqual(stats["failure.robots_unavailable"],1)
        self.assertEqual(stats["failure.http_404"],1)
        self.assertNotIn("private",json.dumps(stats))

    @patch("vm1.commercial_scan.page")
    def test_semantic_passage_boundaries(self, page):
        candidate = shortlist([hit()],judge,set(),1)[0][0]
        for text, expected in [(ISSUE,1), (ISSUE+" Contact staff@pine.example",0), (ISSUE*5,0)]:
            page.return_value = snap("<p>"+text+"</p>",hit()["url"],False)
            self.assertEqual(verify(candidate,None,judge)["eligible_passages"],expected)

    # Reproductions of known misses. Remove expectedFailure as each defect is fixed.
    @unittest.expectedFailure
    def test_fixed_price_does_not_imply_resolution(self):
        self.assertIsNone(exclusion(hit(text="We charge a fixed price. "+GAP),set()))

    @unittest.expectedFailure
    def test_cross_query_selection_should_be_order_independent(self):
        rows = [hit(text="Welcome to our business"),hit(text=GAP,query="stock")]
        self.assertEqual(shortlist(rows,lambda *_:False,set(),2),
                         shortlist(rows[::-1],lambda *_:False,set(),2))
