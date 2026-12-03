"""setup_wizard: the answers become config files that pass check_config, and searches.yaml keeps its other settings."""
import json
import re
import sys
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
import setup_wizard as w  # noqa: E402

ANSWERS = {
    "resume": "resumes/resume.pdf", "full_name": "Sam Fixture", "first_name": "Sam", "email": "sam@fixture.test",
    "phone": "555-0199", "address": "", "city": "Denver", "state": "CO", "zip": "80202", "country": "United States",
    "linkedin": "linkedin.com/in/sam-fixture", "portfolio": "",
    "roles": ["Product Manager", "Business Analyst"], "title_exclude_levels": [r"\bintern\b"], "title_exclude": [],
    "excluded_companies": ["Acme"], "locations": ["Remote", "Denver, CO"], "us_only": True, "timezone": "America/Denver",
    "authorized": True, "need_sponsorship": True, "visa": "F-1 OPT", "current_title": "Analyst",
    "current_company": "Fixture Co", "years": "3", "degree": "Master's Degree", "school": "Fixture State",
    "languages": "English", "salary": "90000", "salary_low": "85000", "salary_high": "100000", "salary_minimum": "70000",
    "employment_type": "Full-time or W2 contract", "notice": "2 weeks", "start_date": "Immediately",
    "relocation": "Open to relocation", "arrangement": "Remote or hybrid", "travel": "Up to 25%",
    "gender": "Female", "race": w.DECLINE, "veteran": w.DECLINE, "disability": w.DECLINE,
    "common": {k: "No" for k in ("age_18_or_over", "previously_employed_here", "referred_by", "non_compete",
                                 "government_employee", "security_clearance", "background_check", "drug_test",
                                 "drivers_license", "how_heard", "sms_consent", "pronouns")},
    "highlights": ["Cut report time 40%"], "skills": ["SQL"], "never_say": [], "daily_target": "20", "confirmed": True,
}


def examples():
    return {n: json.loads((KIT / "config" / f"{n}.example.json").read_text()) for n in ("settings", "profile", "candidate_facts")}


class Wizard(unittest.TestCase):
    def test_build_files(self):
        s, p, f = w.build_files(ANSWERS, examples())
        self.assertTrue(s["need_sponsorship"])
        self.assertEqual(s["salary_minimum"], 70000)
        self.assertEqual(s["region_priority"], ["remote", r"\bDenver\b"])
        self.assertTrue(re.search(s["scan_title_keep"], "Senior Business Analyst II", re.I))
        self.assertTrue(re.search(s["scan_title_keep"], "Product Manager, Growth", re.I))
        self.assertEqual(p["eeo_voluntary"]["gender"], "Female")
        self.assertEqual(p["work_authorization"]["require_sponsorship"], "Yes")
        self.assertTrue(f["answers_confirmed"])
        self.assertIn("sponsorship", f["answers"]["sponsorship"])
        self.assertEqual(f["answers"]["salary"][:8], "$90,000 ")
        self.assertEqual(p["personal"]["password"], "")

    def test_searches_yaml_keeps_rest(self):
        tpl = (KIT / "config" / "searches.example.yaml").read_text()
        out = w.searches_yaml(tpl, ["Product Manager"], ["Remote", "Denver, CO"])
        self.assertIn('{query: "Product Manager", tier: 1}', out)
        self.assertIn('{location: "Remote", remote: true}', out)
        self.assertIn('{location: "Denver, CO", remote: false}', out)
        self.assertNotIn("product owner", out)
        self.assertIn("location_accept:", out)
        self.assertIn("defaults:", out)

    def test_split_list(self):
        self.assertEqual(w.split_list(" a, b ,,c "), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
