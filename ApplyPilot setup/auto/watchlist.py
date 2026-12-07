#!/usr/bin/env python3
"""Watch your chosen companies' career sites for new openings in your role sets (config/companies.json).

  python3 watchlist.py                    -> checks every company, adds new openings to the jobs database
  python3 watchlist.py --dry-run          -> shows what it would add; changes nothing
  python3 watchlist.py --list             -> each company and the job board it was found on
  python3 watchlist.py --add <careers url> [--name "Company"]   -> adds a company, then checks it once (dry run)

2026-12-06: added. Run twice a day by the scan schedule (auto/install_schedule.py), before the job-board search.
Reads each company's public job-board API, with no browser and no AI:
  Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday (myworkdayjobs.com / myworkdaysite.com)
A careers page on the company's own site is opened once to find which of those boards it uses (cached in
watchlist_boards.json); if it uses none, the company is listed under "check by hand" in the daily digest.
Openings whose title matches a role set (and not title_exclude / scan_title_drop), in the US when us_only is on, are
added to the jobs database under site 'watchlist' (INSERT OR IGNORE, never changes an existing job). Scoring takes
them first and build_queue.py puts them first in their site group. Each opening is reported once
(watchlist_seen.txt) in Applications/watchlist/<date>.md, with a macOS notification when there is anything new.
"""
import argparse
import concurrent.futures as cf
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(KIT))
import glassdoor_bridge as gb  # noqa: E402  (postings, insert, key, wanted, COLUMNS)
import recover_links as rl  # noqa: E402  (fetch, board_jobs, slugs, text_of, UA)
from settings import CONFIG, ROLE_SETS, SETTINGS as S  # noqa: E402
from ro_db import open_ro  # noqa: E402
from sponsorship import SPON  # noqa: E402
from us_only import non_us_location  # noqa: E402

COMPANIES = CONFIG / "companies.json"
BOARDS = HERE / "watchlist_boards.json"
SEEN = HERE / "watchlist_seen.txt"
DIGEST = KIT / "Applications" / "watchlist"
DB = gb.DB
SITE = "watchlist"
WORKDAY_PAGES = 3  # 20 results a page, per role-set search, per Workday company

PATTERNS = [
    ("greenhouse", re.compile(r"(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?(?P<id>(?!embed\b)[\w-]+)", re.I)),
    ("greenhouse", re.compile(r"boards-api\.greenhouse\.io/v1/boards/(?P<id>[\w-]+)", re.I)),
    ("lever", re.compile(r"jobs\.lever\.co/(?P<id>[\w.-]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/(?P<id>[\w.%-]+)", re.I)),
    ("workable", re.compile(r"apply\.workable\.com/(?!api\b)(?P<id>[\w-]+)", re.I)),
    ("smartrecruiters", re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/(?P<id>[\w-]+)", re.I)),
    ("workday", re.compile(r"(?P<base>https?://(?P<tenant>[\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?(?P<site>(?!wday\b)[\w-]+)", re.I)),
    ("workday", re.compile(r"(?P<base>https?://wd\d+\.myworkdaysite\.com)/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/(?P<tenant>[\w-]+)/(?P<site>[\w-]+)", re.I)),
]


def detect(url):
    """(kind, id) for a job-board URL, else None. Workday's id is {base, tenant, site}; the others' is the board slug."""
    for kind, rx_ in PATTERNS:
        m = rx_.search(url or "")
        if m:
            if kind == "workday":
                return kind, {"base": m["base"].lower(), "tenant": m["tenant"], "site": m["site"],
                              "recruiting": "myworkdaysite" in m["base"].lower()}
            return kind, m["id"].lower()
    return None


def resolve(company, cache, fetch=rl.fetch, board_jobs=rl.board_jobs):
    """(kind, id) of the job board a company uses, or None. Tries the URL itself, then links on the careers page,
    then the company name as a Greenhouse / Lever / Ashby board name. Remembered in `cache` (unknown ones for a week)."""
    url = company["url"]
    hit = cache.get(url)
    week_ago = date.fromordinal(date.today().toordinal() - 7).isoformat()
    if hit and (hit.get("board") or hit.get("checked", "") > week_ago):
        return tuple(hit["board"]) if hit.get("board") else None
    board = detect(url)
    if not board:
        try:
            board = detect(fetch(url))
        except Exception:
            board = None
    if not board:
        for slug in rl.slugs(company.get("name") or ""):
            for kind in ("greenhouse", "lever", "ashby"):
                try:
                    if board_jobs(kind, slug) is not None:
                        board = (kind, slug)
                        break
                except Exception:
                    continue
            if board:
                break
    cache[url] = {"board": list(board) if board else None, "checked": date.today().isoformat()}
    return board


def workday_post(wd, path, payload=None):
    url = f"{wd['base']}/wday/cxs/{wd['tenant']}/{wd['site']}{path}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                 method="POST" if payload is not None else "GET",
                                 headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": rl.UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def workday_url(wd, path):
    site = f"recruiting/{wd['tenant']}/{wd['site']}" if wd.get("recruiting") else wd["site"]
    return f"{wd['base']}/en-US/{site}{path}"


def workday_postings(wd, searches):
    """Openings found by each role-set search on one Workday site (no description yet: see describe())."""
    out = {}
    for q in searches or [""]:
        for page in range(WORKDAY_PAGES):
            d = workday_post(wd, "/jobs", {"appliedFacets": {}, "limit": 20, "offset": 20 * page, "searchText": q})
            for j in d.get("jobPostings", []):
                path = j.get("externalPath") or ""
                if path and path not in out:
                    out[path] = dict(title=j.get("title"), url=workday_url(wd, path), apply=workday_url(wd, path),
                                     location=j.get("locationsText") or "", text="", salary="", path=path)
            if 20 * (page + 1) >= int(d.get("total") or 0):
                break
    return list(out.values())


def smartrecruiters_postings(slug):
    d = json.loads(rl.fetch(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100", rl.BOARD_TIMEOUT))
    return [dict(title=j.get("name"), url=f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
                 apply=f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
                 location=", ".join(x for x in ((j.get("location") or {}).get(k) for k in ("city", "region", "country")) if x),
                 text="", salary="") for j in d.get("content", [])]


def postings(board, searches):
    """Open postings on a board as dicts(title, url, apply, location, text, salary)."""
    kind, ident = board
    if kind in ("greenhouse", "lever", "ashby"):
        return gb.postings(kind, ident)
    if kind == "workable":
        return [dict(title=t, url=u, apply=u, location=loc, text="", salary="") for t, u, loc in rl.board_jobs(kind, ident) or []]
    if kind == "smartrecruiters":
        return smartrecruiters_postings(ident)
    if kind == "workday":
        return workday_postings(ident, searches)
    return []


def describe(board, p):
    """Fill in a Workday opening's description (only for new matches, one call each). Others come with it or get
    it from ApplyPilot's enrich step."""
    if board[0] == "workday" and not p.get("text"):
        try:
            info = workday_post(board[1], p["path"]).get("jobPostingInfo") or {}
            p["text"] = rl.text_of(info.get("jobDescription"))
            p["location"] = info.get("location") or p["location"]
        except Exception:
            pass
    return p


def matches(p, want=gb.wanted, us_only=None, need_sponsorship=None):
    """A wanted title (role sets / scan_title_keep, minus excluded titles), in the US when us_only is on, and a posting
    that doesn't refuse visa sponsorship when need_sponsorship is on (only seen once the description is there)."""
    us_only = S["us_only"] if us_only is None else us_only
    need_sponsorship = S["need_sponsorship"] if need_sponsorship is None else need_sponsorship
    return (want(p.get("title")) and not (us_only and non_us_location(p.get("location") or ""))
            and not (need_sponsorship and SPON.search(p.get("text") or "")))


def searches():
    """Search words for Workday sites: every role set's queries (or none, which lists everything)."""
    return list(dict.fromkeys(q for r in ROLE_SETS for q in r.get("queries", [])))


def check_company(company, cache, seen, known):
    """{'company', 'board', 'new': [postings], 'open': n, 'error'} for one company."""
    out = {"company": company.get("name") or company["url"], "url": company["url"], "board": None, "new": [], "open": 0,
           "error": None}
    try:
        board = resolve(company, cache)
        out["board"] = board
        if not board:
            return out
        found = [p for p in postings(board, searches()) if p.get("title") and p.get("apply") and matches(p)]
        out["open"] = len(found)
        new = [describe(board, p) for p in found if gb.key(p["apply"]) not in known and p["url"] not in seen]
        out["new"] = [p for p in new if matches(p)]  # again: Workday search results say only "2 Locations"; details name them
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    return out


def rows_for(results, stamp):
    """Rows (gb.COLUMNS order) to add to the jobs table."""
    return [(p["apply"], p["title"], p.get("salary") or None, (p.get("text") or "")[:500] or None, p.get("location") or "",
             SITE, SITE, stamp, p.get("text") or None, p["apply"], stamp if p.get("text") else None, r["company"])
            for r in results for p in r["new"]]


def digest(results, now):
    """Markdown for this run: new openings per company, then companies to check by hand and errors."""
    lines = [f"## {now:%H:%M} check: {sum(len(r['new']) for r in results)} new"]
    for r in results:
        for p in r["new"]:
            lines.append(f"- **{r['company']}**: [{p['title']}]({p['apply']}) ({p.get('location') or 'location n/a'})")
    hand = [r for r in results if not r["board"] and not r["error"]]
    if hand:
        lines.append("\nCheck by hand (no public job board found): " + ", ".join(f"[{r['company']}]({r['url']})" for r in hand))
    errs = [r for r in results if r["error"]]
    if errs:
        lines.append("\nCouldn't check: " + "; ".join(f"{r['company']} ({r['error']})" for r in errs))
    return "\n".join(lines) + "\n"


def notify(n, companies):
    try:
        subprocess.run(["osascript", "-e", f'display notification "{n} new opening(s): {companies[:120]}" with title "Job watchlist"'],
                       timeout=10, capture_output=True)
    except Exception:
        pass


def load_companies():
    if not COMPANIES.exists():
        return []
    return [c for c in json.loads(COMPANIES.read_text()).get("companies", []) if c.get("url")]


def add_company(url, name):
    data = json.loads(COMPANIES.read_text()) if COMPANIES.exists() else {"companies": []}
    if any(c.get("url") == url for c in data["companies"]):
        print("Already on the watchlist.")
    else:
        data["companies"].append({"name": name or "", "url": url})
        COMPANIES.write_text(json.dumps(data, indent=2) + "\n")
        print(f"Added {name or url} to {COMPANIES.name}.")
    return {"name": name or "", "url": url}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="report only; change nothing")
    ap.add_argument("--list", action="store_true", help="each company and the job board it uses")
    ap.add_argument("--add", metavar="URL", help="add a company's careers URL, then check it (dry run)")
    ap.add_argument("--name", default="", help="company name for --add")
    ap.add_argument("--company", default="", help="only companies whose name contains this")
    a = ap.parse_args()
    companies = [add_company(a.add, a.name)] if a.add else load_companies()
    companies = [c for c in companies if a.company.lower() in (c.get("name") or c["url"]).lower()]
    if not companies:
        sys.exit(f"No companies to watch. Add them to {COMPANIES} (see companies.example.json), or: watchlist.py --add <url>")
    dry = a.dry_run or bool(a.add)
    cache = json.loads(BOARDS.read_text()) if BOARDS.exists() else {}
    if a.list:
        for c in companies:
            b = resolve(c, cache)
            print(f"{c.get('name') or '?':28} {(b[0] if b else 'check by hand'):16} {c['url']}")
        BOARDS.write_text(json.dumps(cache, indent=1))
        return
    seen = set(SEEN.read_text().split()) if SEEN.exists() else set()
    known = set()
    if DB.exists():
        with open_ro(DB, 30) as c:
            known = {gb.key(u) for pair in c.execute("SELECT url, application_url FROM jobs") for u in pair if u}
    with cf.ThreadPoolExecutor(6) as ex:
        results = list(ex.map(lambda co: check_company(co, cache, seen, known), companies))
    for r in results:  # the same opening listed by two searches or companies is added once
        r["new"] = [p for p in r["new"] if gb.key(p["apply"]) not in known and not known.add(gb.key(p["apply"]))]
    now = datetime.now(ZoneInfo(S["timezone"]))
    new = sum(len(r["new"]) for r in results)
    for r in results:
        state = r["error"] or (f"{r['board'][0]}, {r['open']} matching open, {len(r['new'])} new" if r["board"] else "check by hand")
        print(f"{r['company'][:28]:28} {state}")
        for p in r["new"][:10]:
            print(f"   + {p['title'][:60]} | {(p.get('location') or '')[:30]} | {p['apply']}")
    print(f"watchlist: {len(results)} companies, {new} new opening(s){' (dry run: nothing saved)' if dry else ''}")
    BOARDS.write_text(json.dumps(cache, indent=1))
    if dry:
        return
    if new:
        if DB.exists():
            gb.insert(DB, rows_for(results, datetime.now(timezone.utc).isoformat()))
        else:
            print("watchlist: no jobs database yet (run setup.sh and a first scan); openings are in the digest only")
        notify(new, ", ".join(r["company"] for r in results if r["new"]))
    with open(SEEN, "a") as fh:
        fh.writelines(p["url"] + "\n" for r in results for p in r["new"])
    DIGEST.mkdir(parents=True, exist_ok=True)
    day = DIGEST / f"{now:%Y-%m-%d}.md"
    with open(day, "a") as fh:
        fh.write(("" if day.exists() and day.stat().st_size else f"# Watchlist {now:%Y-%m-%d}\n\n") + digest(results, now) + "\n")


if __name__ == "__main__":
    main()
