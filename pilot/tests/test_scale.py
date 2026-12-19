import unittest

from vm1.scale import daily_capacity_plan


class DailyCapacityPlanTests(unittest.TestCase):
    def rows(self, n=400):
        result = {}
        for i in range(n):
            result[f"company-{i}.example"] = {
                "commercial_target_fit": "y" if i < 30 else "n",
                "buyer_access_confirmed": "y" if i < 24 else "n" if i < 30 else "",
                "contact_route_confirmed": "y" if i < 20 else "n" if i < 24 else "",
                "email_verified": "y" if i < 16 else "n" if i < 20 else "",
                "jurisdiction_cleared": "y" if i < 12 else "n" if i < 16 else "",
                "recipient_type_cleared": "y" if i < 10 else "n" if i < 12 else "",
            }
        return result

    def test_conditional_funnel_projection_uses_only_confirmed_labels(self):
        result = daily_capacity_plan(self.rows())
        self.assertEqual(result["status"], "measured_projection")
        self.assertEqual([s["labeled"] for s in result["stages"]], [400, 300, 240, 200, 160, 120])
        self.assertEqual([s["positive"] for s in result["stages"]], [300, 240, 200, 160, 120, 100])
        self.assertEqual(result["estimated_assessed_needed_per_day"], 400)
        self.assertEqual(result["target_sendable_per_day"], 100)

    def test_insufficient_labels_produce_no_projection(self):
        result = daily_capacity_plan(self.rows(12))
        self.assertEqual(result["status"], "insufficient_human_labels")
        self.assertIsNone(result["estimated_assessed_needed_per_day"])
        self.assertIsNone(result["observed_joint_yield"])

    def test_unlabelled_values_are_not_treated_as_negative(self):
        rows = self.rows()
        for row in rows.values():
            row["contact_route_confirmed"] = ""
        result = daily_capacity_plan(rows)
        stage = next(s for s in result["stages"] if s["id"] == "contact_route")
        self.assertEqual(stage["labeled"], 0)
        self.assertEqual(stage["positive"], 0)
        self.assertIsNone(stage["rate"])
        self.assertIsNone(result["estimated_assessed_needed_per_day"])

    def test_projection_is_conditional_not_independent_marginals(self):
        rows = self.rows()
        result = daily_capacity_plan(rows)
        # 300/400 * 240/300 * 200/240 * 160/200 * 120/160 * 100/120 = 100/400
        self.assertEqual(result["observed_joint_yield"], 0.25)
        self.assertEqual(result["estimated_assessed_needed_per_day"], 400)

    def test_bad_target_and_minimum_are_rejected(self):
        with self.assertRaises(ValueError):
            daily_capacity_plan(self.rows(), target=0)
        with self.assertRaises(ValueError):
            daily_capacity_plan(self.rows(), minimum_per_stage=0)


if __name__ == "__main__":
    unittest.main()
