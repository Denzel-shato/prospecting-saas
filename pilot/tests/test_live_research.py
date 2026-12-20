import json
import unittest
from unittest.mock import patch

from vm1.fetch import FetchResult
from vm1.live_research import plans, investigate, run, discover, safe
from vm1.discovery import DiscoveryBlocked
from vm1.scope_review import worksheet
from vm1.research_eval import CASES
from vm1.commercial_scan import ALTERNATIVE
from vm1.semantic_review import REVIEWER

ROOT = "https://pine.example/"
GAP = "Our website is not linked to our inventory. Please phone first."
ORDER = "We manually enter orders in our billing system every morning."


def seed(path="", source="current", **extra):
    return dict(url=ROOT+path, source=source, **extra)


class Fetch:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def fetch(self, url):
        self.calls.append(url)
        text = self.pages.get(url, "http_404")
        if not text.startswith("<"):
            self.failure_code = text
            return FetchResult(url,error=text)
        return FetchResult(url,status=200,text=text,fetched_at="fixture")


def check(html, judge=None):
    return investigate(next(plans([seed()],set())),Fetch({ROOT:html}),judge)


class LiveTests(unittest.TestCase):
    def test_development_controls_research_only(self):
        for key, label, text in CASES:
            with self.subTest(key=key):
                result = check("<p>"+text+"</p>")
                self.assertEqual(bool(result["findings"]),label)
                if label:
                    self.assertEqual(result["commercial"]["priority"],"hold")
                    self.assertEqual(result["budget"],"unknown")

    def test_policy_and_false_context(self):
        for html in [
            "<p>If the website does not reflect our inventory, contact support.</p>",
            "<p>Our inventory is updated in real time. We ship daily.</p>",
            "<p>We help businesses manually enter orders into billing platforms.</p>",
            "<p>We no longer manually enter orders into our software.</p>",
            "<p>We do not need to manually enter orders into billing.</p>",
            "<blockquote>"+GAP+"</blockquote>", "<footer>"+GAP+"</footer>",
            "<p>We do not share data with advertising partners. We process orders daily.</p>",
            "<p>Our newsletter is not linked to your account. Orders usually ship today.</p>",
            "<p>Our team teaches you how to use spreadsheets for orders.</p>",
            "<p>We manually enter orders for the purpose of training only.</p>",
        ]:
            with self.subTest(html=html):
                self.assertFalse(check(html)["findings"])

    def test_independent_examples(self):
        for text in [
            "We manually transfer each invoice from the shop to our ledger.",
            "Our online stock is not synchronised with branch sales.",
            "Our inventory is updated overnight and is not real time.",
            "Our staff re-enter payments at closing time after each shift.",
        ]:
            with self.subTest(text=text):
                self.assertTrue(check("<p>"+text+"</p>")["findings"])

    def test_private_excerpt_and_resolution(self):
        result = check("<p>"+"Welcome. "*70+GAP+" info@pine.example</p><p>We resolved this yesterday.</p>",
                       lambda i,t:i!=ALTERNATIVE)
        self.assertNotIn("@",json.dumps(result["findings"]))
        self.assertTrue(result["source"]["check_resolution"])
        self.assertEqual(result["review_queue"],"needs_evidence")

    def test_recover_dead_link_and_prevent_offsite(self):
        f = Fetch({ROOT:'<a href="/faq">FAQ</a><a href="https://other.example/faq">FAQ</a>',
                   ROOT+"faq":"<p>"+GAP+"</p>"})
        report = run([seed("gone")],set(),f,1)
        self.assertEqual(f.calls,[ROOT+"gone",ROOT,ROOT+"faq"])
        self.assertEqual(report["summary"]["current"]["recovered"],1)
        self.assertFalse(report["results"][0]["first_page_rule"])
        self.assertEqual(worksheet(report)[0]["source_url"],ROOT+"faq")
        self.assertNotIn("pine",json.dumps(report["summary"]))

    def test_no_recovery_on_policy_denial(self):
        for reason in ["robots_policy","robots_unavailable","http_429","http_403"]:
            f = Fetch({ROOT+"faq":reason,ROOT:"<p>"+GAP+"</p>"})
            result = run([seed("faq")],set(),f,1)
            self.assertEqual(f.calls,[ROOT+"faq"])
            self.assertEqual(result["results"][0]["status"],"unreachable")

    def test_disagreement_does_not_hide_other_finding(self):
        def judge(prompt, text):
            if prompt == REVIEWER and text == GAP:
                return False
            return prompt != ALTERNATIVE
        result = check("<p>"+GAP+"</p><p>"+ORDER+"</p>", judge)
        self.assertEqual(result["source"]["excerpt"],ORDER)
        self.assertEqual(len(result["findings"]),2)
        self.assertTrue(result["findings"][1]["disagreement"])
        self.assertEqual(result["review_queue"],"priority")
        self.assertNotIn("recipient",result)

    def test_budget_and_source_isolation(self):
        rows = [seed("old","archive",excerpt=GAP),seed("new"),seed("new")]
        self.assertFalse(list(plans(rows,{"pine.example"})))
        f = Fetch({ROOT+"new":"<p>Welcome to the store.</p>"})
        result = run(rows,set(),f,1,pages=1)
        self.assertEqual(result["pool"],1)
        self.assertEqual(f.calls,[ROOT+"new"])
        self.assertNotIn(GAP,json.dumps(result))
        self.assertFalse(result["results"][0]["findings"])
        for url in [ROOT+"login",ROOT+"news/faq",ROOT+"faq?q=1","http://pine.example/",
                    "https://user@pine.example","https://pine.example:8443/"]:
            self.assertFalse(safe(url,"pine.example"))

    @patch("vm1.live_research.search",return_value=([],[{"error":"blocked"}]))
    @patch("vm1.live_research.breweries",return_value=[dict(name="Pine",market="United States",
           url=ROOT,sector="brewery",source="Open Brewery DB")])
    @patch("vm1.live_research.directory",side_effect=DiscoveryBlocked("blocked"))
    def test_partial_provider(self,*mocks):
        rows, counts = discover()
        self.assertEqual(rows[0]["url"],ROOT)
        self.assertEqual(counts["bookshop"],"blocked")
        self.assertEqual(counts["completed_queries"],0)

    def test_resume_exclusions_order_and_revalidation(self):
        from vm1.live_research import resume
        from vm1.commercial_scan import PHRASES
        first = run([dict(url="https://oak.example/",source="archive",excerpt="Welcome"),
                     seed("faq","archive",excerpt=GAP)],set(),Fetch({}),1)
        self.assertEqual(first["visited_domains"],["pine.example"])
        first["sources"] = {"done":[PHRASES[0],"invalid"]}
        first["pending"].extend([seed(),seed("login"),dict(url="https://ash.example/",source="current")])
        rows, excluded, completed = resume(first,{"ash.example"})
        second = run(rows,excluded,Fetch({}),3)
        self.assertEqual(second["visited_domains"],["oak.example"])
        self.assertEqual(completed,[PHRASES[0]])

    def test_fresh_archive_query_resume(self):
        from vm1.commercial_scan import PHRASES
        with patch("vm1.live_research.directory",return_value=[]), \
             patch("vm1.live_research.breweries",return_value=[]), \
             patch("vm1.live_research.search",return_value=([],[])) as search:
            discover(0,PHRASES[:3])
            search.assert_called_once_with(phrases=list(PHRASES[3:]))
            discover(0,PHRASES)
            self.assertEqual(search.call_count,1)

    def test_current_only_private_cli(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from contextlib import redirect_stdout
        from io import StringIO
        import os
        from vm1.live_research import main
        old = os.umask(0o077)
        self.addCleanup(os.umask,old)
        with TemporaryDirectory() as folder:
            csv = Path(folder)/"current.csv"
            out = Path(folder)/"new.json"
            previous = Path(folder)/"previous.json"
            previous.write_text(json.dumps(dict(visited_domains=[],pending=[
                dict(url="https://other.example/",source="archive")])))
            csv.write_text("url,name\n"+ROOT+",Pine\n")
            fetch = Fetch({ROOT:"<p>"+GAP+"</p>"})
            log = StringIO()
            with patch("sys.argv",["research","--current",str(csv),"--current-only",
                                   "--continue-from",str(previous),"--out",str(out)]), \
                 patch("vm1.live_research.discover") as discover_mock, \
                 patch("vm1.live_research.ObservedFetcher",return_value=fetch),redirect_stdout(log):
                main()
            discover_mock.assert_not_called()
            self.assertEqual(fetch.calls,[ROOT])
            self.assertNotIn("pine",log.getvalue())
            self.assertEqual(json.loads(out.read_text())["pending"][0]["source"],"archive")
            self.assertEqual(out.stat().st_mode & 0o077,0)
