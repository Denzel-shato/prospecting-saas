import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from vm1.discovery import DiscoveryBlocked
from vm1.problem_first import main, screen
from vm1.problem_search import ArchiveClient, QUERIES, search


class SearchTests(unittest.TestCase):
    def test_extract_and_deduplicate(self):
        client = Mock()
        client.request_json.return_value = {"response_items": [
            {"originalURL": "https://shop.example/faq", "tstamp": "20250201",
             "snippet": "Our <em>website</em> is not linked to our inventory.&nbsp;Check availability."},
            None, {"snippet": "no source"}]}
        sleep = Mock()
        rows, queries = search(client, sleep)
        self.assertEqual(len(queries), len(QUERIES))
        self.assertEqual(sleep.call_count, len(QUERIES)-1)
        found, counts = screen(rows)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["archive_timestamp"], "20250201")
        self.assertEqual(found[0]["status"], "unverified_search_result")
        self.assertEqual(counts["duplicate_company"], len(QUERIES)-1)

    def test_partial_failure_stops(self):
        client = Mock()
        client.request_json.side_effect = [{"response_items": []}, DiscoveryBlocked("HTTP 429")]
        rows, queries = search(client, lambda _: None)
        self.assertEqual(queries[-1]["error"], "HTTP 429")
        self.assertEqual(client.request_json.call_count, 2)

    def test_unexpected_response_is_not_empty_success(self):
        client = Mock()
        client.request_json.return_value = {"error": "unavailable"}
        self.assertIn("error", search(client)[1][0])

    def test_single_retry_only_for_failed_network_query(self):
        client = Mock()
        error = DiscoveryBlocked("network failure")
        error.__cause__ = TimeoutError()
        client.request_json.side_effect = [{"response_items": []}, error, {"response_items": []}, error]
        _, queries = search(client, lambda _: None)
        urls = [call.args[1] for call in client.request_json.call_args_list]
        self.assertEqual(len(urls), 4)
        self.assertNotEqual(urls[0], urls[1])
        self.assertEqual(urls[1], urls[2])
        self.assertIn("error", queries[-1])

    def test_fixed_host(self):
        with self.assertRaises(DiscoveryBlocked):
            ArchiveClient().request_json("GET", "https://other.example/")

    def test_no_csv_and_no_live_visit_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"out.json"
            with patch("sys.argv", ["cmd", "--search", "--out", str(out)]), \
                    patch("vm1.problem_search.search", return_value=(
                        [{"url":"https://shop.example/", "excerpt":"We cannot keep track of orders."}],
                        [{"hits":1}])), patch("vm1.problem_first.PoliteFetcher") as fetch:
                main()
                fetch.assert_not_called()
                self.assertEqual(json.loads(out.read_text())["statuses"], {"unverified_search_result": 1})
