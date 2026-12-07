"""Company watchlist (auto/watchlist.py): finding a company's job board, matching openings, the digest. No network."""
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import watchlist as w


class Detect(unittest.TestCase):
    def test_boards(self):
        self.assertEqual(w.detect("https://boards.greenhouse.io/stripe/jobs/123"), ("greenhouse", "stripe"))
        self.assertEqual(w.detect("https://job-boards.greenhouse.io/embed/job_board?for=acme"), ("greenhouse", "acme"))
        self.assertEqual(w.detect("https://jobs.lever.co/plaid"), ("lever", "plaid"))
        self.assertEqual(w.detect("https://jobs.ashbyhq.com/ramp"), ("ashby", "ramp"))
        self.assertEqual(w.detect("https://apply.workable.com/acme/"), ("workable", "acme"))
        self.assertEqual(w.detect("https://jobs.smartrecruiters.com/Visa"), ("smartrecruiters", "visa"))
        self.assertIsNone(w.detect("https://stripe.com/jobs"))

    def test_workday(self):
        kind, wd = w.detect("https://workday.wd5.myworkdayjobs.com/en-US/Workday/job/x")
        self.assertEqual((kind, wd["tenant"], wd["site"], wd["recruiting"]), ("workday", "workday", "Workday", False))
        self.assertEqual(w.workday_url(wd, "/job/a"), "https://workday.wd5.myworkdayjobs.com/en-US/Workday/job/a")
        kind, wd = w.detect("https://wd5.myworkdaysite.com/en-US/recruiting/acme/Careers")
        self.assertEqual((wd["tenant"], wd["site"], wd["recruiting"]), ("acme", "Careers", True))
        self.assertEqual(w.workday_url(wd, "/job/a"), "https://wd5.myworkdaysite.com/en-US/recruiting/acme/Careers/job/a")


class Resolve(unittest.TestCase):
    def test_board_link_on_the_careers_page(self):
        page = '<a href="https://boards.greenhouse.io/acme">Open roles</a>'
        cache = {}
        board = w.resolve({"name": "Acme", "url": "https://acme.com/careers"}, cache, fetch=lambda u: page,
                          board_jobs=lambda k, s: None)
        self.assertEqual(board, ("greenhouse", "acme"))
        self.assertEqual(cache["https://acme.com/careers"]["board"], ["greenhouse", "acme"])

    def test_company_name_as_board_name(self):
        board = w.resolve({"name": "Acme Health", "url": "https://acme.com/careers"}, {}, fetch=lambda u: "<html></html>",
                          board_jobs=lambda k, s: [] if (k, s) == ("lever", "acmehealth") else None)
        self.assertEqual(board, ("lever", "acmehealth"))

    def test_no_board_is_remembered(self):
        cache = {}
        self.assertIsNone(w.resolve({"name": "Zz", "url": "https://zz.example/jobs"}, cache, fetch=lambda u: "",
                                    board_jobs=lambda k, s: None))
        self.assertIsNone(w.resolve({"name": "Zz", "url": "https://zz.example/jobs"}, cache,
                                    fetch=lambda u: self.fail("fetched again"), board_jobs=lambda k, s: None))


class Matching(unittest.TestCase):
    def test_title_and_us_only(self):
        want = lambda t: "engineer" in t.lower()
        self.assertTrue(w.matches({"title": "Backend Engineer", "location": "New York, NY"}, want, us_only=True))
        self.assertFalse(w.matches({"title": "Account Executive", "location": "New York, NY"}, want, us_only=True))
        self.assertFalse(w.matches({"title": "Backend Engineer", "location": "Ireland, Dublin"}, want, us_only=True))
        self.assertTrue(w.matches({"title": "Backend Engineer", "location": "Ireland, Dublin"}, want, us_only=False))

    def test_no_sponsorship_is_dropped(self):
        want = lambda t: True
        job = {"title": "Backend Engineer", "location": "Remote, US", "text": "Visa sponsorship is not available."}
        self.assertFalse(w.matches(job, want, us_only=True, need_sponsorship=True))
        self.assertTrue(w.matches(job, want, us_only=True, need_sponsorship=False))
        self.assertTrue(w.matches({**job, "text": "We sponsor H-1B."}, want, us_only=True, need_sponsorship=True))

    def test_rows_and_digest(self):
        results = [{"company": "Acme", "url": "https://acme.com/careers", "board": ("lever", "acme"), "error": None,
                    "new": [{"title": "Backend Engineer", "url": "u1", "apply": "https://jobs.lever.co/acme/1/apply",
                             "location": "Remote, US", "text": "Build APIs", "salary": ""}]},
                   {"company": "Own Site", "url": "https://own.example/jobs", "board": None, "error": None, "new": []}]
        rows = w.rows_for(results, "2026-12-06T12:00:00+00:00")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0][5], rows[0][9], rows[0][11]), ("watchlist", "https://jobs.lever.co/acme/1/apply", "Acme"))
        md = w.digest(results, datetime(2026, 12, 6, 7, 0))
        self.assertIn("1 new", md)
        self.assertIn("[Backend Engineer](https://jobs.lever.co/acme/1/apply)", md)
        self.assertIn("Check by hand", md)
        self.assertIn("Own Site", md)


class Insert(unittest.TestCase):
    def test_adds_the_company_column_when_missing(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "jobs.db"
            with sqlite3.connect(db) as c:  # an ApplyPilot database before the patched job-board scan ever ran
                c.execute("CREATE TABLE jobs (url TEXT PRIMARY KEY, title TEXT, salary TEXT, description TEXT, location TEXT, "
                          "site TEXT, strategy TEXT, discovered_at TEXT, full_description TEXT, application_url TEXT, "
                          "detail_scraped_at TEXT)")
            row = ("https://jobs.lever.co/acme/1", "Backend Engineer", None, None, "Remote, US", "watchlist", "watchlist",
                   "2026-12-06", None, "https://jobs.lever.co/acme/1", None, "Acme")
            w.gb.insert(db, [row])
            w.gb.insert(db, [row])  # again: column exists, row ignored
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT company, site FROM jobs").fetchall(), [("Acme", "watchlist")])


if __name__ == "__main__":
    unittest.main()
