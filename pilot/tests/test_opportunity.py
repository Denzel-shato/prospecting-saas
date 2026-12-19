import unittest

from vm1.opportunity import assess_opportunity
from vm1.problem_fit import score_problem_fit


class CommercialOpportunityTests(unittest.TestCase):
    def test_no_problem_evidence_is_unknown_and_has_no_project_claim(self):
        opp = assess_opportunity(score_problem_fit([], None))
        self.assertEqual(opp["scope_class"], "unknown")
        self.assertIsNone(opp["project_hypothesis"])
        self.assertEqual(opp["commercial_value"]["status"], "not_assessed")
        self.assertIsNone(opp["commercial_value"]["estimated_value_usd"])
        self.assertTrue(opp["human_review_required"])

    def test_one_problem_maps_to_bounded_improvement(self):
        pf = {
            "matched_problems": [{
                "category": "manual_data_handling", "solution": "workflow_automation",
                "evidence_ids": ["ev-1"],
            }]
        }
        opp = assess_opportunity(pf)
        self.assertEqual(opp["scope_class"], "focused_improvement")
        self.assertIn("workflow-automation", opp["project_hypothesis"].lower())
        self.assertEqual(opp["evidence_ids"], ["ev-1"])
        self.assertEqual(opp["commercial_value"]["target_floor_usd"], 1500)
        self.assertEqual(opp["commercial_value"]["target_fit"], "unverified")

    def test_two_categories_propose_integration_scope_without_price(self):
        pf = {"matched_problems": [
            {"category": "manual_data_handling", "solution": "workflow_automation", "evidence_ids": ["a"]},
            {"category": "integration_gap", "solution": "system_integration", "evidence_ids": ["b"]},
        ]}
        opp = assess_opportunity(pf)
        self.assertEqual(opp["scope_class"], "integration_project")
        self.assertEqual(opp["commercial_value"]["estimated_value_usd"], None)
        self.assertEqual(opp["commercial_value"]["status"], "not_assessed")
        self.assertEqual(opp["evidence_ids"], ["a", "b"])

    def test_three_distinct_categories_propose_multi_workstream_scope(self):
        pf = {"matched_problems": [
            {"category": "manual_data_handling", "solution": "workflow_automation", "evidence_ids": ["a"]},
            {"category": "integration_gap", "solution": "system_integration", "evidence_ids": ["b"]},
            {"category": "operational_delay_or_backlog", "solution": "custom_operations_software", "evidence_ids": ["c"]},
        ]}
        opp = assess_opportunity(pf)
        self.assertEqual(opp["scope_class"], "multi_workstream_system")
        self.assertEqual(len(opp["problem_categories"]), 3)
        self.assertEqual(len(opp["review_questions"]), 5)

    def test_never_generates_budget_loss_urgency_or_purchase_intent(self):
        opp = assess_opportunity({
            "matched_problems": [{"category": "integration_gap", "solution": "system_integration",
                                  "evidence_ids": ["e"]}]
        })
        self.assertEqual(opp["buyer_access"], "unverified")
        self.assertEqual(opp["urgency"], "unverified")
        self.assertTrue(any("budget" in x for x in opp["prohibited_inferences"]))
        self.assertIsNone(opp["commercial_value"]["estimated_value_usd"])

    def test_duplicate_evidence_ids_are_deduplicated(self):
        opp = assess_opportunity({"matched_problems": [
            {"category": "manual_data_handling", "solution": "workflow_automation", "evidence_ids": ["e", "e"]},
            {"category": "integration_gap", "solution": "system_integration", "evidence_ids": ["e"]},
        ]})
        self.assertEqual(opp["evidence_ids"], ["e"])


if __name__ == "__main__":
    unittest.main()
