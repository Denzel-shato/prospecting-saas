"""Multi-industry candidate discovery tests. Offline, fictional response records only."""
import unittest
from urllib.parse import urlsplit

from vm1.discovery import (
    ApiClient, DiscoveryBlocked, WikidataAdapter, WikidataGeneralCompanyAdapter,
    build_adapters,
)


class QueueClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def request_json(self, method, url, form=None, accept=""):
        self.calls.append((method, url, accept))
        if not self.responses:
            raise AssertionError("unexpected request")
        return self.responses.pop(0)


def binding(item, label, site, **extra):
    row = {
        "item": {"value": f"http://www.wikidata.org/entity/{item}"},
        "itemLabel": {"value": label},
        "website": {"value": site},
    }
    for key, value in extra.items():
        row[key] = {"value": value}
    return row


def id_response(class_id, label, country_id="Q30", country_label="United States"):
    return {"results": {"bindings": [
        {"q": {"value": f"http://www.wikidata.org/entity/{class_id}"}, "l": {"value": label}},
        {"q": {"value": f"http://www.wikidata.org/entity/{country_id}"}, "l": {"value": country_label}},
    ]}}


class MultiIndustryDiscoveryTests(unittest.TestCase):
    def test_general_company_adapter_uses_company_class_not_software_class(self):
        adapter = WikidataGeneralCompanyAdapter(QueueClient())
        query = adapter.build_query()
        self.assertIn("wd:Q783794", query)
        self.assertNotIn("wd:Q1058914", query)
        self.assertIn("wd:Q30", query)
        self.assertIn("wdt:P856", query)

    def test_general_company_adapter_verifies_entity_class_and_geography(self):
        client = QueueClient(id_response("Q783794", "company"))
        adapter = WikidataGeneralCompanyAdapter(client)
        adapter._verify_ids()
        self.assertEqual(len(client.calls), 1)
        self.assertIn("Q783794", client.calls[0][1])

    def test_wrong_company_class_label_fails_closed(self):
        client = QueueClient(id_response("Q783794", "business organization"))
        adapter = WikidataGeneralCompanyAdapter(client)
        with self.assertRaises(DiscoveryBlocked):
            adapter._verify_ids()

    def test_general_company_parser_preserves_first_party_url_and_record_provenance(self):
        client = QueueClient()
        adapter = WikidataGeneralCompanyAdapter(client)
        rows = [
            binding("Q1", "Northstar Logistics", "https://northstar.example",
                    desc="logistics and distribution company", employees="28"),
            binding("Q2", "Harbor Dental", "https://harbor.example",
                    desc="dental practice", employees="12"),
            binding("Q3", "Market Goods", "https://market.example",
                    desc="online retail company"),
        ]
        candidates = adapter.parse({"results": {"bindings": rows}}, "2026-12-19T00:00:00+00:00")
        self.assertEqual({c.name for c in candidates},
                         {"Northstar Logistics", "Harbor Dental", "Market Goods"})
        logistics = next(c for c in candidates if c.name == "Northstar Logistics")
        self.assertEqual(logistics.attrs["description"], "logistics and distribution company")
        self.assertEqual(logistics.attrs["employees"], 28)
        self.assertEqual(logistics.discovery_method, "automated")
        self.assertEqual(logistics.source, "wikidata_companies")
        self.assertEqual(logistics.source_id, "Q1")
        self.assertEqual(logistics.source_license, "CC0 (Wikidata)")
        self.assertEqual(logistics.url, "https://northstar.example")

    def test_worldwide_company_query_excludes_india_and_us_mode_is_us_scoped(self):
        worldwide = WikidataGeneralCompanyAdapter(QueueClient(), worldwide=True)
        self.assertIn("wd:Q668", worldwide.build_query())
        self.assertNotIn("wd:Q30", worldwide.build_query())
        us = WikidataGeneralCompanyAdapter(QueueClient(), worldwide=False)
        self.assertIn("wd:Q30", us.build_query())
        self.assertNotIn("wd:Q668", us.build_query())

    def test_general_source_is_registered_as_free_keyless(self):
        adapters = build_adapters(["wikidata_companies"], client=QueueClient())
        self.assertEqual(len(adapters), 1)
        self.assertIsInstance(adapters[0], WikidataGeneralCompanyAdapter)
        with self.assertRaises(Exception):
            build_adapters(["apollo"], client=QueueClient())

    def test_existing_software_company_adapter_remains_narrow(self):
        adapter = WikidataAdapter(QueueClient())
        self.assertIn("wd:Q1058914", adapter.build_query())
        self.assertNotIn("wd:Q783794", adapter.build_query())


if __name__ == "__main__":
    unittest.main()
