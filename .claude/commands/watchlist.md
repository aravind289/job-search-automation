---
description: Add companies to the career-site watchlist, list them, or check them now.
argument-hint: [add <careers url> [name] | list | check]
---

Manage the company watchlist (`ApplyPilot setup/config/companies.json`, checked at every scheduled scan by `auto/watchlist.py`). Arguments: $ARGUMENTS

- **add <url> [name]**: run `python3 "ApplyPilot setup/auto/watchlist.py" --add "<url>" --name "<name>"`. It saves the company and checks it once without saving any jobs. Report which job board it found (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday) and how many open roles match their role sets. If it says "check by hand", tell them the site has no public job board the watchlist can read, so it will be listed in the daily digest for them to look at. Several URLs: add each one.
- **list**: run `python3 "ApplyPilot setup/auto/watchlist.py" --list` and show the table.
- **check** (or no argument): run `python3 "ApplyPilot setup/auto/watchlist.py" --dry-run` and summarise the new openings per company. Ask before running it without `--dry-run` (that adds the openings to the jobs database for scoring).

If they give a company name without a URL, ask for the careers page link; don't guess it.
The day's findings are in `ApplyPilot setup/Applications/watchlist/<date>.md`.
