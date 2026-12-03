"""Glassdoor bridge (glassdoor_bridge.py): selection, matching and inserts. No network; databases in temp folders."""
import sqlite3
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import glassdoor_bridge as gb  # noqa: E402
import site_groups as sg  # noqa: E402

SETTINGS = {"scan_title_keep": "product|analyst", "scan_title_drop": [r"\b(director|vp)\b"],
            "title_exclude": [r"\blead\b"], "title_exclude_levels": [r"\bintern\b"]}


class Selection(unittest.TestCase):
    def setUp(self):
        keep, drop = gb.title_rules(SETTINGS)
        self.want = partial(gb.wanted, keep=keep, drop=drop)

    def test_wanted_uses_keep_and_every_drop_list(self):
        self.assertTrue(self.want("Product Manager"))
        self.assertTrue(self.want("Business Systems Analyst"))
        for t in ("Software Engineer", "Director, Product", "Product Lead", "Product Intern", "", None):
            self.assertFalse(self.want(t), t)

    def test_empty_keep_keeps_every_title(self):
        keep, drop = gb.title_rules({"scan_title_keep": ""})
        self.assertIsNone(keep)
        self.assertTrue(gb.wanted("Software Engineer", keep=keep, drop=drop))

    def test_candidates(self):
        rows = [("g1", "Product Manager", "Acme", "Remote"), ("g2", "Product Lead", "Acme", "Remote"),
                ("g3", "Product Owner", "", "Austin, TX"), ("g4", "Business Systems Analyst", "Beta", "London, UK"),
                ("g5", "Software Engineer", "Gamma", "New York, NY"), ("g6", "Product Analyst", "Delta", ""),
                ("g7", "Product Analyst", "Epsilon", None)]
        self.assertEqual([r[0] for r in gb.candidates(rows, {"g6"}, self.want, us_only=True)], ["g1", "g7"])
        self.assertEqual([r[0] for r in gb.candidates(rows, {"g6"}, self.want, us_only=False)], ["g1", "g4", "g7"])

    def test_key_treats_ashby_form_and_posting_as_one(self):
        self.assertEqual(gb.key("https://jobs.ashbyhq.com/acme/abc/application"),
                         gb.key("https://jobs.ashbyhq.com/acme/abc?utm_source=x"))


class Matching(unittest.TestCase):
    def test_posting_for_reads_the_right_board(self):
        calls = []

        def fake(kind, slug):
            calls.append((kind, slug))
            return [{"url": "https://jobs.ashbyhq.com/acme/other", "text": "no"},
                    {"url": "https://jobs.ashbyhq.com/acme/abc", "apply": "https://jobs.ashbyhq.com/acme/abc/application", "text": "yes"}]

        p = gb.posting_for("https://jobs.ashbyhq.com/acme/abc/application", fake)
        self.assertEqual(p["text"], "yes")
        self.assertEqual(calls, [("ashby", "acme")])
        self.assertIsNone(gb.posting_for("https://apply.workable.com/acme/j/123/", fake))
        self.assertEqual(len(calls), 1)  # Workable links are kept without a board read

    def test_new_rows_skips_known_and_unmatched(self):
        found = [(("g1", "Product Manager", "Acme", "Remote"), "https://boards.greenhouse.io/acme/jobs/1"),
                 (("g2", "Product Owner", "Beta", "Austin, TX"), None),
                 (("g3", "Product Analyst", "Gamma", "Remote"), "https://jobs.lever.co/gamma/x"),
                 (("g4", "Product Manager", "Acme", "Remote"), "https://boards.greenhouse.io/acme/jobs/1")]
        known = {gb.key("https://jobs.lever.co/gamma/x")}
        posting = {"title": "Product Manager, Payments", "text": "Full description", "location": "Remote - US", "salary": "$1"}
        add = gb.new_rows(found, known, "2026-12-03T00:00:00+00:00", lambda u: posting)
        self.assertEqual(len(add), 1)  # g2 unmatched, g3 already known, g4 same link as g1
        row = dict(zip([c.strip() for c in gb.COLUMNS.split(",")], add[0]))
        self.assertEqual(row["site"], "glassdoor_bridge")
        self.assertEqual(row["title"], "Product Manager, Payments")
        self.assertEqual(row["full_description"], "Full description")
        self.assertEqual(row["application_url"], "https://boards.greenhouse.io/acme/jobs/1")
        self.assertEqual(row["company"], "Acme")
        self.assertEqual(sg.group_for(row["site"], row["application_url"]), "glassdoor")

    def test_new_rows_without_posting_keeps_the_link(self):
        add = gb.new_rows([(("g1", "Product Manager", "Acme", "Denver, CO"), "https://apply.workable.com/acme/j/1/")],
                          set(), "2026-12-03T00:00:00+00:00", lambda u: None)
        row = dict(zip([c.strip() for c in gb.COLUMNS.split(",")], add[0]))
        self.assertIsNone(row["full_description"])
        self.assertIsNone(row["detail_scraped_at"])
        self.assertEqual((row["title"], row["location"]), ("Product Manager", "Denver, CO"))


class Insert(unittest.TestCase):
    def test_insert_adds_and_never_replaces(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "jobs.db"
            with sqlite3.connect(db) as c:
                c.execute(f"CREATE TABLE jobs (url TEXT PRIMARY KEY, title TEXT, salary TEXT, description TEXT, location TEXT, "
                          "site TEXT, strategy TEXT, discovered_at TEXT, full_description TEXT, application_url TEXT, "
                          "detail_scraped_at TEXT, company TEXT, applied_at TEXT)")
                c.execute("INSERT INTO jobs (url, title, site) VALUES ('https://x/1', 'Old', 'indeed')")
            gb.insert(db, [("https://x/1", "New", None, None, "", gb.SITE, gb.SITE, "t", None, "https://x/1", None, "Acme"),
                           ("https://x/2", "PM", None, None, "", gb.SITE, gb.SITE, "t", None, "https://x/2", None, "Acme")])
            with sqlite3.connect(db) as c:
                got = c.execute("SELECT url, title, site FROM jobs ORDER BY url").fetchall()
            self.assertEqual(got, [("https://x/1", "Old", "indeed"), ("https://x/2", "PM", "glassdoor_bridge")])


if __name__ == "__main__":
    unittest.main()
