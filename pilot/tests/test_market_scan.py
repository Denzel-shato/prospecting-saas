import json
import unittest
from unittest.mock import Mock, patch

from tests.util import snap
from vm1.buyer_access import access
from vm1.market_scan import balanced, benchmark, breweries, directory, inspect_site, scan
from vm1.discovery import DiscoveryBlocked
from vm1.problem_first import screen


def row(host="birch.example", country="Canada", sector="bookshop"):
    return dict(name="Birch", market=country, sector=sector, source="fixture", url="https://"+host+"/")


class MarketTest(unittest.TestCase):
    def test_balance_and_prior_domains(self):
        rows = [row(),row(),row("two.example"),row("three.example","Australia","winery"),
                row("skip.example"),row("facebook.com")]
        sites = list(balanced(rows, {"skip.example"}))
        self.assertEqual([s["domain"] for s in sites], ["birch.example","three.example","two.example"])

    def test_directory_keeps_market(self):
        api = Mock()
        api.request_json.return_value = {"results":{"bindings":[{
            key:{"value":value} for key,value in dict(country="http://www.wikidata.org/entity/Q16",
            item="Q1", website="https://store.example", name="Store").items()}]}}
        self.assertEqual(directory(api,"bookshop",0)[0]["market"],"Canada")
        api.request_json.return_value = [dict(name="Test",website_url="http://a.example",
            country="Canada",brewery_type=t) for t in ("closed","micro","planning")]
        self.assertEqual(len(breweries(api,"Canada",0)),1)

    @patch("vm1.market_scan.time.sleep")
    @patch("vm1.market_scan.directory",side_effect=DiscoveryBlocked("HTTP 429"))
    @patch("vm1.market_scan.breweries",return_value=[])
    def test_source_failure_isolated(self, brewery, wiki, sleep):
        results = scan(1,0,set())
        self.assertEqual(wiki.call_count,1)
        self.assertEqual(brewery.call_count,4)
        self.assertIn("error",results["sources"]["winery"])

    def test_only_explicit_matching_address(self):
        for address,expected in [("alice.parker@birch.example",True),("office@birch.example",False),
                                 ("alice.parker@outside.example",False),("",False)]:
            card = snap("<p>Alice Parker, Founder"+(" — "+address if address else "")+"</p>",
                        "https://birch.example/team",False)
            people, _ = access([card],"birch.example","Birch")
            self.assertEqual(bool(people[0]["published_email"]),expected)
            self.assertFalse(access([card],"other.example","Other")[0])

    def test_relocation_is_last(self):
        rows = [dict(url="https://a.example/factory-relocation", excerpt="Our website is not linked to stock."),
                dict(url="https://b.example/", excerpt="Our website is not linked to stock.")]
        found, _ = screen(rows)
        self.assertEqual(found[0]["domain"], "b.example")
        self.assertTrue(found[-1]["temporary_warning"])

    def test_real_world_patterns(self):
        for excerpt in ("Our website does not reflect our store inventory.",
                        "Our products are not linked in real time with our shop sales.",
                        "Our in-store inventory is not reflected online."):
            self.assertTrue(screen([dict(url="https://birch.example/shop",excerpt=excerpt)])[0])

    @patch("vm1.market_scan.page")
    def test_evidence_before_buyers(self, fetch):
        company = next(balanced([row()],set()))
        home = snap('<a href="/team">Our team</a><p>Welcome</p>',company["url"])
        fetch.return_value = home
        self.assertEqual(inspect_site(company,None)["status"],"no_confirmed_signal")
        fetch.assert_called_once()
        fetch.side_effect = [snap('<a href="/team">Our team</a><p>Our website is not linked to our inventory.</p>',
                                  company["url"]),
                             snap("<p>Alice Parker, Founder — alice.parker@birch.example</p>",
                                  company["url"]+"team",False)]
        review = inspect_site(company,None)
        self.assertTrue(review["direct"])
        self.assertEqual(review["commercial_fit"],"unverified")
        report = benchmark([review],{"contacted":100,"replies":1})
        self.assertIsNone(report["review_rate_difference"])
        self.assertEqual(report["manual_reply_rate"],.01)
        self.assertNotIn("alice",json.dumps(report))
        self.assertEqual(benchmark([review],{"researched":10,"reviews":3})["review_rate_difference"],.7)
