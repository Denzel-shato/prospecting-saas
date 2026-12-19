import unittest

from vm1.evidence import extract_evidence
from vm1.policy import baseline_policy, load_policy, PolicyError
from vm1.score import score_company
from vm1.problem_fit import score_problem_fit
import tests.util as u


def sample_policy():
    raw = baseline_policy().to_dict()
    raw["problem_fit"] = {
        "signals": [
            {"category": "manual_data_handling", "points": 20, "solution": "workflow_automation"},
            {"category": "integration_gap", "points": 25, "solution": "system_integration"},
            {"category": "operational_delay_or_backlog", "points": 15, "solution": "custom_operations_software"},
        ],
        "cap_points": 40,
        "possible_at": 15,
        "strong_at": 30,
    }
    return raw


class ProblemFitTests(unittest.TestCase):
    def evidence(self, html):
        snap = u.snap(html)
        return extract_evidence("acme.example", [snap])

    def test_no_problem_evidence_is_unknown_not_negative(self):
        result = score_problem_fit([], sample_policy()["problem_fit"])
        self.assertEqual(result["tier"], "unknown")
        self.assertIsNone(result["score"])
        self.assertEqual(result["matched_problems"], [])

    def test_single_explicit_problem_maps_to_solution(self):
        evidence = self.evidence("<p>Our team still uses spreadsheets to track incoming orders.</p>")
        result = score_problem_fit(evidence, sample_policy()["problem_fit"])
        self.assertEqual(result["tier"], "possible_signal")
        self.assertEqual(result["score"], 20)
        self.assertEqual(result["solution_paths"], ["workflow_automation"])
        self.assertEqual(result["matched_problems"][0]["category"], "manual_data_handling")
        self.assertTrue(result["evidence_ids"])

    def test_distinct_problem_categories_accumulate_and_cap(self):
        evidence = self.evidence(
            "<p>Our team still uses spreadsheets to track orders.</p>"
            "<p>Our systems do not sync customer updates between departments.</p>"
            "<p>Our operations face delays processing customer requests.</p>"
        )
        result = score_problem_fit(evidence, sample_policy()["problem_fit"])
        self.assertEqual(result["score"], 40)
        self.assertEqual(result["tier"], "strong_signal")
        self.assertEqual(len(result["matched_problems"]), 3)
        self.assertEqual(result["solution_paths"], [
            "custom_operations_software", "system_integration", "workflow_automation"
        ])

    def test_duplicate_evidence_for_same_category_scores_once(self):
        evidence = self.evidence(
            "<p>Our team still uses spreadsheets to track orders.</p>"
            "<p>Our staff still uses spreadsheets to reconcile orders.</p>"
        )
        result = score_problem_fit(evidence, sample_policy()["problem_fit"])
        self.assertEqual(result["score"], 20)
        self.assertEqual(len(result["matched_problems"]), 1)

    def test_problem_fit_never_changes_company_qualification(self):
        evidence = self.evidence("<p>Our team still uses spreadsheets to track orders.</p>")
        policy_without = baseline_policy()
        policy_with = load_policy(sample_policy())
        before = score_company(evidence, [], homepage_ok=True, policy=policy_without)
        after = score_company(evidence, [], homepage_ok=True, policy=policy_with)
        self.assertEqual((before.total, before.tier, before.company_type, before.disposition),
                         (after.total, after.tier, after.company_type, after.disposition))
        self.assertEqual(after.problem_fit["score"], 20)
        self.assertEqual(before.problem_fit["tier"], "not_configured")

    def test_problem_fit_has_separate_explainable_criterion(self):
        evidence = self.evidence("<p>Our systems do not sync customer updates.</p>")
        result = score_company(evidence, [], homepage_ok=True, policy=load_policy(sample_policy()))
        criterion = next(c for c in result.criteria if c["criterion"] == "problem_fit")
        self.assertEqual(criterion["status"], "possible_signal")
        self.assertTrue(criterion["evidence_ids"])

    def test_invalid_problem_category_is_rejected(self):
        raw = sample_policy()
        raw["problem_fit"]["signals"][0]["category"] = "we_need_a_new_crm"
        with self.assertRaises(PolicyError):
            load_policy(raw)

    def test_duplicate_problem_categories_are_rejected(self):
        raw = sample_policy()
        raw["problem_fit"]["signals"].append(dict(raw["problem_fit"]["signals"][0]))
        with self.assertRaises(PolicyError):
            load_policy(raw)

    def test_invalid_threshold_order_is_rejected(self):
        raw = sample_policy()
        raw["problem_fit"]["strong_at"] = raw["problem_fit"]["possible_at"]
        with self.assertRaises(PolicyError):
            load_policy(raw)

    def test_problem_fit_policy_is_optional_for_legacy_policies(self):
        result = score_company([], [], homepage_ok=True, policy=baseline_policy())
        self.assertEqual(result.problem_fit["tier"], "not_configured")


if __name__ == "__main__":
    unittest.main()
