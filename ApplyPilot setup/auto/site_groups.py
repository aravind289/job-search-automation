#!/usr/bin/env python3
"""Sort each job into a site group, from where it was found and where its Apply link goes.

Groups (the default apply order; change it with "apply_order" in config/settings.json):
  glassdoor_workday  found on Glassdoor, applies on Workday (needs a Workday sign-in)
  workday            applies on Workday, found anywhere else (needs a Workday sign-in)
  glassdoor          found on Glassdoor, applies on the company's own form
  linkedin           found on LinkedIn (Easy Apply or the company's form)
  other_signin       other sites that need an account first (iCIMS, Taleo, SuccessFactors...)
  other              everything else (Indeed, Greenhouse, Lever, Ashby...)
"""
import collections
import re

# application sites that need an account first (applicant-tracking systems and the largest employers' own portals)
NEEDS_ACCOUNT = ("myworkday", "workdayjobs", "icims", "taleo", "avature", "successfactors", "oraclecloud", "adp.com", "ultipro",
                 "dayforce", "paycomonline", "csod.com", "peopleadmin", "governmentjobs", "brassring", "smartrecruiters",
                 "amazon.jobs", "careers.google", "google.com/about/careers", "careers.microsoft", "linkedin.com/signup")
WORKDAY = re.compile(r"myworkday(jobs|site)?\.com|\.wd\d+\.|workdayjobs", re.I)

GROUPS = ("glassdoor_workday", "workday", "glassdoor", "linkedin", "other_signin", "other")
LABELS = {
    "glassdoor_workday": "Glassdoor jobs that apply on Workday",
    "workday": "Workday (sign-in needed)",
    "glassdoor": "Glassdoor",
    "linkedin": "LinkedIn",
    "other_signin": "Other sites that need an account",
    "other": "Other sites",
}


def needs_account(apply_url):
    """True if the apply page asks you to sign in or create an account before you can apply."""
    a = (apply_url or "").lower()
    return bool(WORKDAY.search(a)) or any(x in a for x in NEEDS_ACCOUNT)


def group_for(source, apply_url):
    """Site group for a job found on `source` (ApplyPilot's site column) whose Apply link is `apply_url`."""
    # 2026-12-03: new. Jobs used to be sorted by score only, and account sites were dropped from the queue.
    src = (source or "").strip().lower()
    src = "glassdoor" if src.startswith("glassdoor") else src  # glassdoor_bridge rows: Glassdoor finds matched to a company board
    a = (apply_url or "").lower()
    workday = bool(WORKDAY.search(a))
    if workday:
        return "glassdoor_workday" if src == "glassdoor" else "workday"
    if src == "glassdoor" or "glassdoor." in a:
        return "glassdoor"
    if src == "linkedin" or "linkedin.com" in a:
        return "linkedin"
    if needs_account(a):
        return "other_signin"
    return "other"


def order_rank(apply_order):
    """{group: rank} from a list of group names; groups left out of the list go last, in their default order."""
    order = [g for g in (apply_order or []) if g in GROUPS]
    order += [g for g in GROUPS if g not in order]
    return {g: i for i, g in enumerate(order)}


def counts(jobs):
    """How many jobs are in each group, in GROUPS order (only groups that have jobs)."""
    c = collections.Counter(j.get("group", "other") for j in jobs)
    return {g: c[g] for g in GROUPS if c[g]}
