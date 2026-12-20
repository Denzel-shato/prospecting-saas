import json
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO
from contextlib import redirect_stdout
import os

from tests.test_live_research import Fetch, ROOT, GAP, seed
from vm1.discovery import DiscoveryBlocked
from vm1.web_discovery import QUERIES, WebIndex, search_web, strength
from vm1.live_research import run, main, safe, resume


def hit(path="faq", text=GAP):
    return dict(url=ROOT+path, content=text, title="Delivery")


class WebTests(unittest.TestCase):
    def test_rate_limits_and_resume(self):
        client, sleep = Mock(), Mock()
        client.request_json.side_effect = [
            {"results":[hit(),None,{},hit(),hit("info","Inventory and order shipping information")]},
            DiscoveryBlocked("429")]
        rows, counts = search_web(client=client, sleep=sleep)
        self.assertEqual(counts["done"],list(QUERIES[:1]))
        self.assertTrue(counts["blocked"])
        self.assertEqual(counts["malformed"],2)
        self.assertEqual([r["search_strength"] for r in rows],[2,1])
        sleep.assert_called_once_with(1.2)
        self.assertEqual(client.request_json.call_count,2)
        client.request_json.side_effect = [{"results":[]}]
        _, retry = search_web(counts["done"], client, sleep, queries=QUERIES[:2])
        self.assertEqual(retry["done"],list(QUERIES[:2]))
        self.assertEqual(retry["requests"],1)
        self.assertTrue(client.request_json.call_args.args[1].startswith("https://api.mwmbl.org/api/v2/search/?q="))

    def test_invalid_schema_and_endpoint(self):
        for bad in (None, {}, {"results":{}}):
            _, result = search_web(client=Mock(request_json=Mock(return_value=bad)))
            self.assertTrue(result["blocked"])
            self.assertFalse(result["done"])
        with self.assertRaises(DiscoveryBlocked):
            WebIndex().request_json("GET","https://somewhere.example/")

    def test_weak_suggestions_and_negative_examples(self):
        self.assertEqual(strength(ROOT,"Shipping","Availability of orders in our store"),1)
        self.assertEqual(strength(ROOT,"Blog","We help automate your inventory for orders"),0)
        self.assertEqual(strength(ROOT,"Software demo","How to improve order delivery"),0)
        self.assertEqual(strength(ROOT,"Stock","Our inventory is not updated in real time."),2)

    def test_keep_strongest_and_dont_trust_snippets(self):
        client = Mock()
        client.request_json.side_effect = [
            {"results":[hit("faq","Order shipping times"),hit("other","Order shipping dates")]},
            {"results":[hit("faq")]}]
        rows, _ = search_web(client=client,sleep=Mock(),queries=QUERIES[:2])
        result = run(rows,set(),Fetch({ROOT+"faq":"<p>All systems working.</p>"}),1,pages=1)
        self.assertEqual(result["results"][0]["attempts"][0]["url"],ROOT+"faq")
        self.assertEqual(result["summary"]["web"]["strong_visited"],1)
        self.assertNotIn(GAP,json.dumps(result))
        self.assertFalse(result["results"][0]["findings"])
        self.assertEqual(run(rows,{"pine.example"},Fetch({}),1)["pool"],0)

    def test_limited_policy_exception(self):
        for path in ["blog/terms","terms/other","news/terms","privacy","pages/legal?x=1"]:
            self.assertFalse(safe(ROOT+path,"pine.example"))
        path = "policies/terms-of-service"
        url = ROOT+path
        judge = Mock(return_value=True)
        f = Fetch({url:"<p>We manually reconcile payments each week.</p><p>"+GAP+"</p>"})
        item = run([seed(path)],set(),f,1,judge,pages=1)["results"][0]
        self.assertEqual(len(item["findings"]),1)
        self.assertTrue(item["findings"][0]["policy_only"])
        self.assertEqual(item["review_queue"],"needs_evidence")
        self.assertEqual(item["commercial"]["priority"],"hold")
        self.assertFalse(item["leaders"])
        judge.assert_not_called()

    def test_web_only_checkpoint_and_privacy(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask,old)
        with TemporaryDirectory() as folder:
            out = Path(folder)/"result.json"
            previous = Path(folder)/"prior.json"
            previous.write_text(json.dumps(dict(visited_domains=[],pending=[seed("archive","archive")],
                                                sources=dict(web_done=list(QUERIES[:1])))))
            search = ([seed("faq","web",search_strength=2),dict(source="web",url="https://ash.example/")],
                      dict(done=list(QUERIES[:2]),blocked=True))
            log = StringIO()
            with patch("sys.argv",["research","--web","--limit","1","--pages","1","--out",str(out),
                                    "--continue-from",str(previous)]), \
                    patch("vm1.live_research.search_web",return_value=search) as provider, \
                    patch("vm1.live_research.discover") as archive, \
                    patch("vm1.live_research.ObservedFetcher",return_value=Fetch({ROOT+"faq":"<p>"+GAP+"</p>"})), \
                    redirect_stdout(log),self.assertRaises(SystemExit):
                main()
            provider.assert_called_once_with(list(QUERIES[:1]))
            archive.assert_not_called()
            self.assertNotIn("pine",log.getvalue())
            report = json.loads(out.read_text())
            self.assertTrue(report["incomplete"])
            rows, visited, _ = resume(report,set())
            self.assertEqual({r["source"] for r in rows},{"archive","web"})
            self.assertEqual(visited,{"pine.example"})
            self.assertEqual(report["sources"]["web_done"],list(QUERIES[:2]))

    def test_review_state_is_a_hold_or_hint_only(self):
        from vm1.live_research import current_rows
        from csv import DictReader
        rows = list(current_rows(DictReader(StringIO(
            "url,review_state,observation\nhttps://pine.example/, Hold ,ignored\n"
            "https://oak.example/,Investigate,fabricated\n"))))
        rows.append(seed("faq","web"))
        f = Fetch({"https://oak.example/":"<p>Nothing here.</p>"})
        report = run(rows,set(),f,2)
        self.assertEqual(f.calls,["https://oak.example/"])
        self.assertEqual(report["results"][0]["status"],"no_live_evidence")
        self.assertNotIn("fabricated",json.dumps(report))
