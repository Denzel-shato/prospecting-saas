import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from vm1.problem_first import screen, investigate

URL = "https://shop.example/faq"
GAP = "Our website is not linked to our inventory."


def row(url=URL, excerpt=GAP, company_id=""):
    return dict(url=url, excerpt=excerpt, company_id=company_id)


class ProblemFirstTests(unittest.TestCase):
    def test_rank_and_dedup(self):
        rows = [row(), row("https://other.example/", GAP + " Check availability."),
                row(URL + "/")]
        found, counts = screen(rows)
        self.assertEqual(found[0]["domain"], "other.example")
        self.assertEqual(counts["duplicate_company"], 1)
        self.assertEqual(found[0]["status"], "unverified_search_result")

    def test_alias_and_exclusions(self):
        rows = [row(company_id="brand"), row("https://second.example/", company_id="Brand")]
        self.assertEqual(len(screen(rows)[0]), 1)
        self.assertFalse(screen(rows, {"second.example"})[0])

    def test_only_current_operational_clues(self):
        for sample in [row(excerpt=GAP+" Now resolved."), row(excerpt="We manually review all requests."),
                       row("https://shop.example/blog/story"), row("https://shop.example/?token=1"),
                       row("https://shop.example/careers"), row("https://linkedin.com/company/a")]:
            self.assertFalse(screen([sample])[0])

    def test_no_deeper_fetch_when_claim_missing_or_redirected(self):
        for url, body in [(URL, "Everything is connected."), ("https://outside.example/", GAP)]:
            fetcher = Mock()
            fetcher.fetch.return_value = SimpleNamespace(ok=True, text=body, final_url=url, fetched_at="now")
            result = investigate(screen([row()])[0][0], fetcher)
            self.assertNotEqual(result["status"], "human_review")
            fetcher.fetch.assert_called_once_with(URL)

    def test_confirmed_statement_only_generates_research(self):
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            SimpleNamespace(ok=True, text=f"<p>{GAP}</p>", final_url=URL, fetched_at="now"),
            SimpleNamespace(ok=True, text="<p>Contact office@shop.example today</p>",
                            final_url="https://shop.example/", fetched_at="now")]
        result = investigate(screen([row()])[0][0], fetcher)
        self.assertEqual(result["published_route"]["email"], "office@shop.example")
        self.assertFalse(result["scope_verified"])
        self.assertNotIn("body", result)
        self.assertEqual(result["status"], "human_review")
