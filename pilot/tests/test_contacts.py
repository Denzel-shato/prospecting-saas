import unittest

from tests.util import snap
from vm1.contacts import extract_public_contacts


class PublicContactExtractionTests(unittest.TestCase):
    def test_published_role_inbox_is_attributed_but_not_verified(self):
        page = snap(
            '<footer><p>For business enquiries email hello@acme.example or call us.</p></footer>',
            "https://acme.example/contact", home=False)
        result = extract_public_contacts("acme.example", [page])
        self.assertEqual(len(result["public_business_inboxes"]), 1)
        inbox = result["public_business_inboxes"][0]
        self.assertEqual(inbox["email"], "hello@acme.example")
        self.assertEqual(inbox["status"], "published_unverified")
        self.assertEqual(inbox["source_url"], page.url)
        self.assertEqual(result["email_verification"], "not_verified")
        self.assertEqual(result["contactability"], "public_route_found")

    def test_personal_and_third_party_addresses_are_not_collected(self):
        page = snap(
            '<section><p>Jane Doe: jane@acme.example</p></section>'
            '<div class="testimonial"><p>Contact hello@client.example</p></div>'
            '<p>Our team: support@vendor.example</p>',
            "https://acme.example/about", home=False)
        result = extract_public_contacts("acme.example", [page])
        self.assertEqual(result["public_business_inboxes"], [])
        self.assertEqual(result["personal_emails_collected"], 0)

    def test_only_allowlisted_role_inboxes_are_collected(self):
        page = snap(
            '<p>hello@acme.example sales@acme.example '
            'founder@acme.example ceo@acme.example jobs@acme.example</p>',
            "https://acme.example/", home=True)
        result = extract_public_contacts("acme.example", [page])
        self.assertEqual(
            [x["email"] for x in result["public_business_inboxes"]],
            ["hello@acme.example", "sales@acme.example"],
        )

    def test_contact_page_is_a_route_not_proof_of_email_verification(self):
        page = snap("<h1>Contact us</h1><p>Use our contact form.</p>",
                    "https://acme.example/contact-us/", home=False)
        result = extract_public_contacts("acme.example", [page])
        self.assertEqual(result["contactability"], "public_route_found")
        self.assertEqual(result["email_verification"], "not_available")
        self.assertEqual(result["public_contact_pages"][0]["status"], "public_route_found")

    def test_third_party_host_snapshot_is_ignored(self):
        page = snap("<p>hello@acme.example</p>", "https://directory.example/acme", home=False)
        result = extract_public_contacts("acme.example", [page])
        self.assertEqual(result["public_business_inboxes"], [])
        self.assertEqual(result["public_contact_pages"], [])


if __name__ == "__main__":
    unittest.main()
