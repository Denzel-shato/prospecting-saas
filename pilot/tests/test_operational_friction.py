import unittest

import tests.util as u
from vm1.evidence import extract_evidence
from vm1.score import score_company


class OperationalFrictionTests(unittest.TestCase):
    def claims(self, *snaps):
        return [e for e in extract_evidence("acme.example", list(snaps))
                if e.claim_type == "signal:operational_friction"]

    def test_extracts_explicit_manual_data_handling(self):
        s = u.snap("<p>Our team still uses spreadsheets to track incoming orders.</p>")
        found = self.claims(s)
        self.assertEqual([e.value for e in found], ["manual_data_handling"])
        self.assertEqual(found[0].source_url, s.url)
        self.assertEqual(found[0].fetched_at, u.TS)
        self.assertIn("not proof of purchase intent", found[0].notes)
        self.assertIn("spreadsheets", found[0].excerpt)

    def test_extracts_explicit_integration_gap(self):
        s = u.snap("<p>Our systems do not sync customer updates between departments.</p>")
        self.assertEqual([e.value for e in self.claims(s)], ["integration_gap"])

    def test_extracts_explicit_delay_or_backlog(self):
        s = u.snap("<p>Our operations face delays when processing customer requests.</p>")
        self.assertEqual([e.value for e in self.claims(s)], ["operational_delay_or_backlog"])

    def test_ignores_testimonials_and_client_sections(self):
        s = u.snap("<section class='testimonials'><p>Our team still uses spreadsheets.</p></section>")
        self.assertEqual(self.claims(s), [])

    def test_ignores_editorial_and_documentation_pages(self):
        blog = u.snap("<p>We manually enter all the data.</p>", "https://acme.example/blog/operations", home=False)
        docs = u.snap("<p>Our systems do not sync records.</p>", "https://acme.example/docs/integrations", home=False)
        self.assertEqual(self.claims(blog, docs), [])

    def test_ignores_generic_automation_marketing_copy(self):
        s = u.snap("<p>We help businesses streamline workflows and integrate their systems.</p>")
        self.assertEqual(self.claims(s), [])

    def test_ignores_resolved_friction(self):
        s = u.snap("<p>We no longer manually enter customer data.</p>")
        self.assertEqual(self.claims(s), [])

    def test_friction_signal_does_not_change_qualification_score(self):
        from vm1.policy import baseline_policy
        s = u.snap("<p>Our team still uses spreadsheets to track orders.</p>")
        evidence = extract_evidence("acme.example", [s])
        without_signal = [e for e in evidence if e.claim_type != "signal:operational_friction"]
        with_signal = score_company(evidence, [], homepage_ok=True, policy=baseline_policy())
        without_signal_result = score_company(without_signal, [], homepage_ok=True, policy=baseline_policy())
        self.assertEqual((with_signal.total, with_signal.tier),
                         (without_signal_result.total, without_signal_result.tier))

    def test_multiple_categories_are_separate_and_deterministic(self):
        s = u.snap("<p>Our team still uses spreadsheets to track orders. Our systems do not sync customer updates.</p>")
        first = self.claims(s)
        second = self.claims(s)
        self.assertEqual([e.value for e in first], ["manual_data_handling", "integration_gap"])
        self.assertEqual([e.to_dict() for e in first], [e.to_dict() for e in second])


if __name__ == "__main__":
    unittest.main()
