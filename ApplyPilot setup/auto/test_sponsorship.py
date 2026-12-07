"""Visa sponsorship check (auto/sponsorship.py): postings that refuse sponsorship are caught, ones that offer it are not."""
import unittest

from sponsorship import SPON, refuses

REFUSE = ["Visa sponsorship is not available for this role.", "Sponsorship is not available", "Sponsorship: not available",
          "Visa sponsorship for this position is not available", "Sponsorship will not be provided",
          "Employment visa sponsorship cannot be provided", "visa sponsorship unavailable", "Sponsorship: None",
          "We are unable to sponsor visas", "We do not sponsor visas", "we don't offer sponsorship", "we don’t offer sponsorship",
          "Company will not sponsor", "No H-1B sponsorship", "This role is not eligible for visa sponsorship",
          "Applicants must be authorized to work in the US without sponsorship", "Must be a U.S. citizen",
          "Active security clearance"]
OFFER = ["Visa sponsorship is available", "We sponsor H-1B", "Visa sponsorship available for the right candidate",
         "We provide sponsorship and relocation", "H-1B sponsorship offered", "Sponsorship not required? We sponsor!",
         "We are a significant sponsor of open source"]


class Sponsorship(unittest.TestCase):
    def test_refusals_are_caught(self):
        for t in REFUSE:
            self.assertTrue(SPON.search(t), t)

    def test_offers_pass(self):
        for t in OFFER:
            self.assertIsNone(SPON.search(t), t)

    def test_refuses_returns_the_words(self):
        self.assertEqual(refuses("Note: visa sponsorship is not available."), "sponsorship is not available")
        self.assertIsNone(refuses(None))


if __name__ == "__main__":
    unittest.main()
