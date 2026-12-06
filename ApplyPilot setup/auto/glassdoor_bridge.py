#!/usr/bin/env python3
"""Make Glassdoor finds applicable: match each listing to the company's own job posting.

2026-12-03: added. Glassdoor gives the scanner only a title and a company (no description, no apply link), so
Glassdoor listings are never scored and the Glassdoor site groups stay empty. This looks each recent Glassdoor
listing with a wanted title up on the company's own public Ashby, Greenhouse, Lever or Workable board (the same
lookup recover_links.py uses). When exactly one opening there has the same title (and a fitting location), that
posting is added as a new job, with its full description and apply link, under site 'glassdoor_bridge'.
Pre-filter, scoring and the queue rules then treat it like any other job, and site_groups puts it in 'glassdoor'.

Usage: python3 glassdoor_bridge.py [--days 14] [--limit 400] [--dry-run] [--daily]
  --daily   run at most once per local day (stamp in ~/.applypilot/.glassdoor-bridge-last-day)
Titles: scan_title_keep, scan_title_drop, title_exclude and title_exclude_levels in config/settings.json.
Listings already checked are remembered in glassdoor_bridge_seen.txt (append-only, gitignored) and skipped.
Adds rows only (INSERT OR IGNORE); never changes or deletes an existing job. No model calls, public APIs only.
"""
import argparse
import concurrent.futures as cf
import json
import re
import sqlite3
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from job_url import normalize as norm  # noqa: E402
from ro_db import open_ro  # noqa: E402
from settings import SETTINGS as S, rx  # noqa: E402
from us_only import non_us_location  # noqa: E402
import recover_links as rl  # noqa: E402

DB = Path.home() / ".applypilot" / "applypilot.db"
SEEN = HERE / "glassdoor_bridge_seen.txt"
STAMP = Path.home() / ".applypilot" / ".glassdoor-bridge-last-day"
SITE = "glassdoor_bridge"  # site_groups.group_for maps this to the 'glassdoor' group

BOARD = re.compile(r"https?://(?:jobs\.ashbyhq\.com/(?P<ashby>[^/?#]+)"
                   r"|(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/(?P<greenhouse>(?!embed\b)[^/?#]+)"
                   r"|jobs\.lever\.co/(?P<lever>[^/?#]+))", re.I)
COLUMNS = ("url, title, salary, description, location, site, strategy, discovered_at, "
           "full_description, application_url, detail_scraped_at, company")


def title_rules(settings):
    """(keep, drop) regexes from settings; keep is None when scan_title_keep is empty (every title kept)."""
    keep = rx(settings.get("scan_title_keep") or "") if settings.get("scan_title_keep") else None
    drop = rx(list(settings.get("scan_title_drop") or []) + list(settings.get("title_exclude") or [])
              + list(settings.get("title_exclude_levels") or []))
    return keep, drop


KEEP, DROP = title_rules(S)


def wanted(title, keep=None, drop=None):
    """True when a title is one you'd apply to: matches the keep pattern and none of the drop patterns."""
    keep, drop = (KEEP, DROP) if keep is None and drop is None else (keep, drop)
    t = title or ""
    return bool(t) and (keep is None or bool(keep.search(t))) and not (drop and drop.search(t))


def key(url):
    """Normalized link with Ashby's trailing /application dropped, so a posting and its form count as one job."""
    k = norm(url or "")
    return k[: -len("/application")] if k.endswith("/application") else k


def candidates(rows, seen, want=wanted, us_only=None):
    """Glassdoor rows (url, title, company, location) worth looking up: wanted title, a company, not checked before,
    and (with us_only on) not outside the US."""
    us_only = S["us_only"] if us_only is None else us_only
    return [r for r in rows if r[0] not in seen and (r[2] or "").strip() and want(r[1])
            and not (us_only and non_us_location(r[3]))]


def postings(kind, slug):
    """Open postings on one Ashby, Greenhouse or Lever board as dicts(title, url, apply, location, text, salary)."""
    try:
        if kind == "ashby":
            d = json.loads(rl.fetch(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
                                    rl.BOARD_TIMEOUT, rl.BOARD_LIMIT))
            return [dict(title=j.get("title"), url=j.get("jobUrl"), apply=j.get("applyUrl") or j.get("jobUrl"),
                         location=j.get("location") or "", text=j.get("descriptionPlain") or rl.text_of(j.get("descriptionHtml")),
                         salary=((j.get("compensation") or {}).get("compensationTierSummary") or ""))
                    for j in d.get("jobs", []) if j.get("isListed", True)]
        if kind == "greenhouse":
            d = json.loads(rl.fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
                                    rl.BOARD_TIMEOUT, rl.BOARD_LIMIT))
            return [dict(title=j.get("title"), url=j.get("absolute_url"), apply=j.get("absolute_url"),
                         location=(j.get("location") or {}).get("name", ""), text=rl.text_of(rl.text_of(j.get("content"))),
                         salary="")
                    for j in d.get("jobs", [])]
        if kind == "lever":
            d = json.loads(rl.fetch(f"https://api.lever.co/v0/postings/{slug}?mode=json", rl.BOARD_TIMEOUT, rl.BOARD_LIMIT))
            if not isinstance(d, list):
                return []
            return [dict(title=j.get("text"), url=j.get("hostedUrl"), apply=j.get("applyUrl") or j.get("hostedUrl"),
                         location=(j.get("categories") or {}).get("location", ""),
                         text=" ".join([j.get("descriptionPlain") or ""] +
                                       [f"{x.get('text', '')}: {rl.text_of(x.get('content'))}" for x in j.get("lists") or []] +
                                       [j.get("additionalPlain") or ""]).strip(),
                         salary="")
                    for j in d]
    except (urllib.error.URLError, ValueError, KeyError, TypeError, OSError):
        return []
    return []


def posting_for(apply_url, fetch_postings=postings):
    """Full posting (title, text, location, salary) from the board the apply link belongs to, or None."""
    m = BOARD.match(apply_url or "")
    if not m:
        return None  # Workable and others: the link alone is still worth keeping, with no description
    kind = m.lastgroup
    want = key(apply_url)
    for p in fetch_postings(kind, m.group(kind).lower()):
        if want in {key(p.get("url") or ""), key(p.get("apply") or "")}:
            return p
    return None


def look_up(company_rows, cache):
    """[(glassdoor row, apply url or None)] for one company's listings, sharing that company's board lookups."""
    out = []
    for row in company_rows:
        try:
            out.append((row, rl.find_on_boards(row[2], row[1], cache, row[3] or "")))
        except Exception:
            out.append((row, None))
    return out


def new_rows(found, known, stamp, fetch_posting=posting_for):
    """Rows to insert (in COLUMNS order) for matched listings whose apply link isn't in the database yet.
    `known` (normalized links already in the database) is updated as rows are added."""
    add = []
    for (url, title, company, location), apply_url in found:
        if not apply_url or key(apply_url) in known:
            continue
        p = fetch_posting(apply_url) or {}
        text = p.get("text") or ""
        known.add(key(apply_url))
        add.append((apply_url, p.get("title") or title, p.get("salary") or None, text[:500] or None,
                    p.get("location") or location or "", SITE, SITE, stamp, text or None, apply_url,
                    stamp if text else None, company))
    return add


def insert(db, rows):
    """Add rows to the jobs table, never replacing an existing job."""
    with sqlite3.connect(db, timeout=60) as c:
        # 2026-12-06: the company column only exists once the patched jobspy scan has run; add it the same way
        if "company" not in {r[1] for r in c.execute("PRAGMA table_info(jobs)")}:
            c.execute("ALTER TABLE jobs ADD COLUMN company TEXT")
        c.executemany(f"INSERT OR IGNORE INTO jobs ({COLUMNS}) VALUES ({','.join('?' * 12)})", rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=14, help="Glassdoor listings found in the last N days (default 14)")
    ap.add_argument("--limit", type=int, default=400, help="listings to look up this run (default 400)")
    ap.add_argument("--dry-run", action="store_true", help="report only; change nothing")
    ap.add_argument("--daily", action="store_true", help="run at most once per local day")
    args = ap.parse_args()
    today = datetime.now(ZoneInfo(S["timezone"])).date().isoformat()
    if args.daily:
        if STAMP.exists() and STAMP.read_text().strip() == today:
            print("glassdoor bridge: already ran today")
            return
        if not args.dry_run:
            STAMP.write_text(today)
    seen = set(SEEN.read_text().split()) if SEEN.exists() else set()
    with open_ro(DB, 30) as c:
        rows = c.execute("SELECT url, title, company, location FROM jobs WHERE site='glassdoor' AND applied_at IS NULL "
                         "AND discovered_at >= date('now', ?) ORDER BY discovered_at DESC", (f"-{args.days} days",)).fetchall()
        known = {key(u) for pair in c.execute("SELECT url, application_url FROM jobs") for u in pair if u}
    todo = candidates(rows, seen)[: args.limit]
    by_company = {}
    for r in todo:
        by_company.setdefault(r[2].strip().lower(), []).append(r)
    cache = json.loads(rl.CACHE.read_text()) if rl.CACHE.exists() else {}
    with cf.ThreadPoolExecutor(8) as ex:
        found = [hit for batch in ex.map(lambda rs: look_up(rs, cache), by_company.values()) for hit in batch]
    add = new_rows(found, known, datetime.now(timezone.utc).isoformat())
    print(f"glassdoor bridge: {len(rows)} recent Glassdoor listings, {len(todo)} with wanted titles checked, "
          f"{len(by_company)} companies, {len(add)} found on the company's own job board")
    for row in add[:15]:
        print(f"  + {row[1][:55]} | {row[11]} | {row[4][:28]} | {row[0]}")
    if args.dry_run:
        return
    if add:
        insert(DB, add)
        print(f"glassdoor bridge: added {len(add)} jobs for scoring")
    with open(SEEN, "a") as fh:
        fh.writelines(r[0] + "\n" for r in todo)
    rl.CACHE.write_text(json.dumps(cache))


if __name__ == "__main__":
    main()
