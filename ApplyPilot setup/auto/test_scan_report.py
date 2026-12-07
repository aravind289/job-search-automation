"""Scan report (auto/scan_report.py): problems grouped and explained, a step failure and an empty scan flagged."""
import unittest
from collections import Counter
from datetime import datetime

import scan_report as sr

LOG = """06:38:05 - ERROR - response status code 429 (blocked: use a proxy)
06:39:05 - ERROR - response status code 429 (blocked: use a proxy)
06:40:00 - INFO - [2] Phase 1: Strategy selection (429 chars briefing)
06:41:00 - INFO - Judge: https://x.io/api -> DROP (auth endpoint, CSRF token error)
06:42:00 - ERROR - Uber: API error at offset 0: HTTP Error 422: Unprocessable Entity
watchlist: 4 companies, 3 new opening(s)
checked 10 unscored jobs; set aside 2; left for AI scoring 8"""


class ScanReport(unittest.TestCase):
    def test_read_log(self):
        summary, problems = sr.read_log(LOG)
        self.assertEqual(len(summary), 2)
        self.assertEqual(problems["ERROR - response status code 429 (blocked: use a proxy)"], 2)
        self.assertEqual(sum(problems.values()), 3)  # INFO and Judge lines are not problems

    def test_report_flags(self):
        t = datetime(2026, 12, 7, 7, 0)
        text, n, total = sr.report(t, t, [], Counter({"ERROR - Uber: API error at offset 0: HTTP Error 422": 1}), {},
                                   {"job boards": 1, "watchlist": 0})
        self.assertIn("## ⚠ Problems", text)
        self.assertIn("job boards failed", text)
        self.assertIn("No new jobs found", text)
        self.assertIn("Workday site refused", text)
        self.assertEqual((n, total), (3, 0))

    def test_clean_scan(self):
        t = datetime(2026, 12, 7, 7, 0)
        text, n, _ = sr.report(t, t, ["watchlist: 1 companies, 0 new opening(s)"], Counter(), {"indeed": 5}, {"x": 0})
        self.assertEqual(n, 0)
        self.assertIn("None.", text)


if __name__ == "__main__":
    unittest.main()
