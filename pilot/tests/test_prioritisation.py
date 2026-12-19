import unittest

from vm1.prioritisation import prioritise_company


class PrioritisationTests(unittest.TestCase):
    def company(self, **overrides):
        row = {
            "tier": "strong",
            "score": {
                "tier": "strong",
                "problem_fit": {"tier": "strong_signal"},
                "opportunity": {"scope_class": "multi_workstream_system"},
            },
            "decision_makers": [{"name": "Alex Example", "role_class": "founder_ceo"}],
            "decision_maker_outcome": "named",
            "evidence": [
                {"level": "source_supported", "source_url": "https://example.com/"},
                {"level": "corroborated", "source_url": "https://example.com/operations"},
            ],
        }
        row.update(overrides)
        return row

    def test_full_evidence_profile_scores_100_and_is_p1(self):
        result = prioritise_company(self.company())
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["band"], "P1")
        self.assertEqual(result["reply_likelihood"]["status"], "not_predicted")
        self.assertIsNone(result["reply_likelihood"]["probability"])

    def test_missing_information_does_not_become_a_negative_reply_prediction(self):
        result = prioritise_company({
            "tier": "possible",
            "score": {"tier": "possible", "problem_fit": {"tier": "unknown"},
                      "opportunity": {"scope_class": "unknown"}},
            "decision_makers": [],
            "decision_maker_outcome": "people_pages_inaccessible",
            "evidence": [],
        })
        self.assertEqual(result["score"], 28)
        self.assertEqual(result["band"], "P3")
        self.assertEqual(result["reply_likelihood"]["status"], "not_predicted")
        self.assertEqual(result["commercial_target_fit"], "unverified")

    def test_founder_visibility_scores_above_unknown_person(self):
        base = self.company()
        founder = prioritise_company(base)
        base["decision_makers"] = []
        base["decision_maker_outcome"] = "no_attributable_person_extracted"
        unknown = prioritise_company(base)
        self.assertGreater(founder["score"], unknown["score"])

    def test_non_assertable_evidence_does_not_increase_evidence_coverage(self):
        base = self.company()
        base["evidence"] = [{"level": "inferred", "source_url": "https://example.com/guess"}]
        result = prioritise_company(base)
        self.assertEqual(result["score"], 95)
        self.assertNotIn("Evidence coverage", [x["factor"] for x in result["reasons"]])

    def test_deterministic_and_explicitly_not_a_valuation(self):
        row = self.company()
        self.assertEqual(prioritise_company(row), prioritise_company(row))
        result = prioritise_company(row)
        self.assertEqual(result["commercial_target_fit"], "unverified")
        self.assertEqual(result["evidence_recency"], "not_scored")
        self.assertTrue(result["human_review_required"])


if __name__ == "__main__":
    unittest.main()
