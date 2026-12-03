"""Site groups (site_groups.py) and the tab picker (open_tabs.pick)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import site_groups as sg  # noqa: E402
import open_tabs  # noqa: E402

WD = "https://acme.wd5.myworkdayjobs.com/en-US/careers/job/Austin/Product-Manager_R123"


class Groups(unittest.TestCase):
    def test_group_for(self):
        cases = [
            (("glassdoor", WD), "glassdoor_workday"),
            (("indeed", WD), "workday"),
            (("linkedin", "https://acme.myworkdaysite.com/recruiting/acme/jobs/1"), "workday"),
            (("glassdoor", "https://boards.greenhouse.io/acme/jobs/1"), "glassdoor"),
            (("glassdoor_bridge", "https://jobs.ashbyhq.com/acme/1"), "glassdoor"),
            (("linkedin", "https://www.linkedin.com/jobs/view/123"), "linkedin"),
            (("indeed", "https://acme.icims.com/jobs/1/job"), "other_signin"),
            (("indeed", "https://jobs.lever.co/acme/1"), "other"),
            ((None, ""), "other"),
        ]
        for args, want in cases:
            self.assertEqual(sg.group_for(*args), want, args)

    def test_needs_account(self):
        self.assertTrue(sg.needs_account(WD))
        self.assertTrue(sg.needs_account("https://acme.taleo.net/careersection/1"))
        self.assertFalse(sg.needs_account("https://jobs.ashbyhq.com/acme/1"))

    def test_order_rank_fills_missing_groups(self):
        rank = sg.order_rank(["linkedin", "nonsense"])
        self.assertEqual(rank["linkedin"], 0)
        self.assertEqual(sorted(rank, key=rank.get)[1:], [g for g in sg.GROUPS if g != "linkedin"])


class Pick(unittest.TestCase):
    QUEUE = [
        {"apply": "https://jobs.lever.co/a/1", "group": "other"},
        {"apply": WD, "group": "glassdoor_workday"},
        {"apply": "https://b.wd1.myworkdayjobs.com/x/job/2", "group": "workday"},
        {"apply": "https://c.wd1.myworkdayjobs.com/x/job/3", "group": "workday"},
        {"apply": "https://www.linkedin.com/jobs/view/9", "group": "linkedin"},
    ]

    def test_first_group_in_order(self):
        plan = open_tabs.pick(self.QUEUE, set(), sg.GROUPS, 10)
        self.assertEqual([g for g, _ in plan], ["glassdoor_workday"])

    def test_skips_handled_and_limits(self):
        skip = {open_tabs.normalize(WD)}
        plan = open_tabs.pick(self.QUEUE, skip, sg.GROUPS, 1)
        self.assertEqual(plan[0][0], "workday")
        self.assertEqual(len(plan[0][1]), 1)

    def test_all_groups_and_named_group(self):
        plan = open_tabs.pick(self.QUEUE, set(), ["linkedin"], 10, all_groups=True)
        self.assertEqual([g for g, _ in plan], ["linkedin", "glassdoor_workday", "workday", "other"])
        plan = open_tabs.pick(self.QUEUE, set(), sg.GROUPS, 10, group="other")
        self.assertEqual([g for g, _ in plan], ["other"])


if __name__ == "__main__":
    unittest.main()
