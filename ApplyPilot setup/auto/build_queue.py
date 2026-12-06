#!/usr/bin/env python3
"""List ApplyPilot jobs that can be applied to now, using the rules in config/settings.json.

Usage: python3 build_queue.py [N]        -> prints the top N (default 10) and writes the full queue.json
       python3 build_queue.py --links N  -> top N scored jobs that still need an apply link
Ordered by site group (apply_order), then fit score, then preferred titles, H-1B sponsor strength (only when need_sponsorship is on), and highest
posted pay; staffing firms, region and easy one-page forms (Greenhouse, Lever, Ashby, Workable...) only break ties.
Dead postings (404 / "no longer accepting") are dropped here for free and remembered in dead.txt, so no agent opens them.
Skips: already applied (DB) or already tried (tried.txt), excluded titles, levels, industries and companies,
no-sponsorship or clearance listings (when you need sponsorship), pay under your minimum, no apply link, non-US roles
(when us_only is on), and (only when include_account_sites is false) sites that need an account first.
Every job gets a site group (site_groups.py: Glassdoor-to-Workday, Workday, Glassdoor, LinkedIn, other sign-in sites,
other) and the queue is worked group by group in the order set by apply_order in config/settings.json.
"""
import json, re, sqlite3, subprocess, sys, collections, urllib.request, concurrent.futures as cf
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import dashboard as d  # parse_salary, resolve_company, DB
from settings import SETTINGS as S, rx, words, resume_for, ROLE_SETS, role_set_rank
from role_sets import interleave

from job_url import normalize as norm
from us_only import non_us_location
from site_groups import NEEDS_ACCOUNT, group_for, needs_account, order_rank, counts, LABELS
tried = {l.strip() for l in (HERE / "tried.txt").read_text().splitlines() if l.strip()} if (HERE / "tried.txt").exists() else set()

SPON = re.compile(r"(not|unable to|cannot|will not|won.t|no)\s+(be\s+)?(able to\s+)?(provide\s+|offer\s+|pursue\s+)?(visa\s+|employment\s+|immigration\s+)?sponsor|"
                  r"not eligible for (visa )?sponsorship|without (the need for |requiring )?(current or future )?(visa |employer |employment |company )?sponsorship|"
                  r"must be (a )?u\.?s\.? citizen|citizenship.{0,20}required|security clearance|green card holders?|\bU\.?S\.? persons?\b|\bITAR\b|work in Canada", re.I)
NEED_SPONSORSHIP = bool(S["need_sponsorship"])
EXCLUDE = rx(S["excluded_industries"])
EXCLUDE_TITLE = rx(S["title_exclude"])
# 2026-12-03: the account-site list moved to site_groups.NEEDS_ACCOUNT (kept under the old name for older callers)
NO_AUTOMATION = NEEDS_ACCOUNT
# 2026-12-03: account sites (Workday...) stay in the queue by default, grouped, instead of always being dropped
INCLUDE_ACCOUNT_SITES = bool(S.get("include_account_sites", True)) or "--include-account-sites" in sys.argv
GROUP_RANK = order_rank(S.get("apply_order"))

MIN_SCORE = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--min=")), S["min_score"]))
# one title pattern may qualify at its own score (settings: special_min_score)
SPECIAL = rx(S["special_min_score"].get("title_pattern", ""))
SPECIAL_MIN = int(S["special_min_score"].get("min_score", MIN_SCORE))
SENIOR = rx(S["senior_title_pattern"])
SENIOR_MIN = int(S["senior_min_score"])
LEVELS = rx(S["title_exclude_levels"])
SALARY_MIN = int(S["salary_minimum"] or 0)
EXCLUDED_COMPANIES = words(S["excluded_companies"])
COMPANY_CAP, CAP_DAYS = int(S["company_cap"]), int(S["company_cap_days"])
PREFERRED = rx(S["preferred_title_pattern"])
STAFFING = words(S["staffing_firms"])
REGIONS = [rx(p) for p in S["region_priority"]]
# 2026-12-06: scores in tailor_score_band qualify only once tailor_queue.py has made a checked, tailored resume for the job
TAILOR_LO, TAILOR_HI = (int(x) for x in S["tailor_score_band"])
TAILORED_FILE = HERE / "tailored.json"
TAILORED = json.loads(TAILORED_FILE.read_text()) if TAILORED_FILE.exists() else {}


def tailored_resume(url):
    """The tailored PDF made for this job (keyed by its posting url), if it passed the checks and still exists."""
    t = TAILORED.get(norm(url or "")) or {}
    return t["pdf"] if t.get("status") == "ready" and t.get("pdf") and Path(t["pdf"]).exists() else None


def score_ok(title, score):
    """Meets the general minimum, or the special title's own minimum; senior titles need senior_min_score."""
    special = bool(SPECIAL.search(title))
    if score < (SPECIAL_MIN if special else MIN_SCORE):
        return False
    return special or not SENIOR.search(title) or score >= SENIOR_MIN


def co_key(name):
    words_ = [w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w not in {"inc", "llc", "ltd", "corp", "co", "company", "the"}]
    return " ".join(words_)


def recent_applications():
    """Submitted applications per company key in the last CAP_DAYS days, from Applications/applications_log.csv."""
    import csv, datetime
    out = collections.Counter()
    log = HERE.parent / "Applications" / "applications_log.csv"
    if not log.exists():
        return out
    cutoff = (datetime.date.today() - datetime.timedelta(days=CAP_DAYS)).isoformat()
    with open(log, newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("status") or "").strip().lower() == "submitted" and (r.get("date") or "") >= cutoff:
                out[co_key(r.get("company"))] += 1
    return out


SHOW = next((int(x) for x in sys.argv[1:] if x.isdigit()), 10)
EASY = ("linkedin.com/jobs/view",  # LinkedIn Easy Apply
        "greenhouse.io", "grnh.se", "lever.co", "ashbyhq.com", "workable.com", "rippling.com", "bamboohr.com",
        "breezy.hr", "recruitee.com", "teamtailor.com", "pinpointhq.com", "jazzhr.com", "applytojob.com")


def region_priority(location):
    for i, pattern in enumerate(REGIONS):
        if pattern.search(location or ""):
            return i
    return len(REGIONS)


DEAD_TXT = re.compile(r"no longer (accepting|available|open)|position (has been )?(filled|closed)|job (is )?(closed|expired|not found)|"
                      r"this job (posting )?(has )?(expired|been removed)|page (you.re looking for )?(cannot be|can.t be|not) found", re.I)
dead_file = HERE / "dead.txt"
dead = {l.strip() for l in dead_file.read_text().splitlines() if l.strip()} if dead_file.exists() else set()
# apply pages whose own text rules the job out (no sponsorship, citizenship, clearance), found for free below
screened_file = HERE / "screened.txt"
screened = {l.split("\t")[0] for l in screened_file.read_text().splitlines() if l.strip()} if screened_file.exists() else set()

# H-1B sponsor tier from DOL LCA/PERM filings, via career-ops' h1b-sponsor plugin (local index, nothing leaves the machine).
# Only used when need_sponsorship is on; ranks within buckets and never drops a job. Cached per company until the index is refreshed.
H1B_ROOT = HERE.parent.parent / "career-ops"
H1B_CHECK = H1B_ROOT / "plugins" / "h1b-sponsor" / "check.mjs"
H1B_META = H1B_ROOT / "data" / "h1b" / "index.ndjson.gz.meta.json"
TIER_CACHE = HERE / "h1b_tiers.json"
TIER_RANK = {"strong": 0, "moderate": 1, "staffing-shop": 1, "unknown": 2, "weak": 3, "none": 4}


def h1b_tiers(companies):
    """{company: tier}. Unresolvable or unchecked companies are left out (treated as 'unknown')."""
    if not NEED_SPONSORSHIP:
        return {}
    try:
        index = json.loads(H1B_META.read_text()).get("sha256", "")
    except Exception:
        return {}  # index not installed: rank as before
    try:
        cache = json.loads(TIER_CACHE.read_text())
    except Exception:
        cache = {}
    if cache.get("index") != index:
        cache = {"index": index, "tiers": {}}
    tiers = cache["tiers"]

    def look(name):
        try:
            out = subprocess.run(["node", str(H1B_CHECK), name, "--json"], cwd=H1B_ROOT,
                                 capture_output=True, text=True, timeout=60)
            return name, json.loads(out.stdout).get("friendlinessTier")
        except Exception:
            return name, None

    missing = sorted({n for n in companies if n and n not in tiers})
    if missing:
        with cf.ThreadPoolExecutor(8) as ex:
            for name, tier in ex.map(look, missing):
                if tier:
                    tiers[name] = tier
        TIER_CACHE.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return tiers


def page_problem(url):
    """'dead' if the posting is gone, 'screened: <words>' if the apply page itself refuses sponsorship or needs
    citizenship/clearance (only checked when you need sponsorship), else None. Network errors count as fine."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/130 Safari/537.36"})
        with urllib.request.urlopen(req, timeout=8) as r:
            page = r.read(400_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return "dead" if e.code in (404, 410) else None
    except Exception:
        return None
    if DEAD_TXT.search(page):
        return "dead"
    if not NEED_SPONSORSHIP:
        return None
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
    m = SPON.search(text)
    return f"screened: {m.group(0)[:60]}" if m else None


def is_dead(url):
    """True if the posting is gone (kept for older callers)."""
    return page_problem(url) == "dead"


def in_band(title, score):
    """Score is in tailor_score_band (and the title isn't a senior one, which needs senior_min_score)."""
    return TAILOR_LO <= score <= TAILOR_HI and not SENIOR.search(title)


def title_problem(title, score, location, tailored=False):
    """Reason a job is ruled out by its title, score or location, else None. `tailored`: it has a checked tailored resume."""
    if not score_ok(title, score) and not (tailored and in_band(title, score)):
        return "tailored resume not made yet" if in_band(title, score) else "below your score minimum for this title"
    if LEVELS.search(title): return "excluded level (title_exclude_levels)"
    if S["us_only"] and non_us_location(location): return "outside the US"
    if EXCLUDE_TITLE.search(title): return "excluded title (title_exclude)"
    return None


c = sqlite3.connect(f"file:{d.DB}?mode=ro", uri=True)
c.row_factory = sqlite3.Row
FLOOR = min(MIN_SCORE, SPECIAL_MIN, TAILOR_LO)

if "--links" in sys.argv:  # scored jobs with no apply link yet: open the posting, copy its Apply link, save with set_link.sh
    rows = c.execute("SELECT * FROM jobs WHERE fit_score>=? AND applied_at IS NULL AND "
                     "(application_url IS NULL OR application_url IN ('','None')) ORDER BY fit_score DESC, scored_at DESC", (FLOOR,)).fetchall()
    rows = [r for r in rows if norm(r["url"]) not in tried and norm(r["url"]) not in dead
            and not title_problem(r["title"] or "", r["fit_score"], r["location"])]
    company = {r["url"]: d.resolve_company(r)[0] for r in rows}
    tiers = h1b_tiers(company.values())
    tier = lambda r: tiers.get(company[r["url"]], "unknown")
    pay = {r["url"]: (lambda lo, hi: hi or lo)(*d.parse_salary(r["salary"])) for r in rows}
    rows.sort(key=lambda r: (-r["fit_score"], not PREFERRED.search(r["title"] or ""), TIER_RANK[tier(r)], -(pay[r["url"]] or 0),
                             not bool(STAFFING.search(company[r["url"]])), region_priority(r["location"])))
    print(f"NEED LINK: {len(rows)}  showing top {min(SHOW, len(rows))}")
    for i, r in enumerate(rows[:SHOW], 1):
        print(f"{i}. [{r['fit_score']} h1b:{tier(r)}] {(r['title'] or '')[:60]} | {company[r['url']]} | {r['url']}")
    sys.exit()
q, why, seen = [], collections.Counter(), set()
for r in c.execute("SELECT * FROM jobs WHERE fit_score>=? AND applied_at IS NULL ORDER BY fit_score DESC, scored_at DESC", (FLOOR,)):
    a = (r["application_url"] or "").strip()
    desc = r["full_description"] or r["description"] or ""
    k = norm(a)
    lo, hi = d.parse_salary(r["salary"])
    if k in tried: why["already tried"] += 1; continue
    if k in dead: why["posting gone"] += 1; continue
    if k in screened: why["apply page refuses sponsorship / needs citizenship"] += 1; continue
    title = r["title"] or ""
    tailored = tailored_resume(r["url"])
    problem = title_problem(title, r["fit_score"], r["location"], bool(tailored))
    if problem: why[problem] += 1; continue
    if EXCLUDE.search(title + " " + desc[:2500]): why["excluded industry"] += 1; continue
    if NEED_SPONSORSHIP and SPON.search(desc): why["no sponsorship / clearance"] += 1; continue
    if SALARY_MIN and hi is not None and hi < SALARY_MIN: why[f"pay below ${SALARY_MIN:,}"] += 1; continue
    if not a or a == "None": why["no apply link"] += 1; continue
    if not INCLUDE_ACCOUNT_SITES and needs_account(a): why["account needed (include_account_sites is off)"] += 1; continue
    company = d.resolve_company(r)[0]
    if EXCLUDED_COMPANIES.search(company): why["company excluded in settings"] += 1; continue
    dup = (company.lower(), re.sub(r"\W+", " ", title.lower()).strip())
    if k in seen or (company and dup in seen): why["duplicate listing"] += 1; continue
    seen.update({k, dup})
    q.append({"score": r["fit_score"], "title": title, "company": company, "location": r["location"],
              "salary": r["salary"], "pay": hi or lo, "apply": a, "url": r["url"], "easy": any(x in a for x in EASY),
              "source": r["site"], "group": group_for(r["site"], a), "needs_account": needs_account(a),
              "preferred": bool(PREFERRED.search(title)), "resume": tailored or resume_for(title), "tailored": bool(tailored),
              "role_set": role_set_rank(title), "watchlist": r["site"] == "watchlist"})

# fetch each apply page once (in parallel, free): drop gone postings and pages whose own text refuses
# sponsorship; both are remembered so no agent ever opens them
with cf.ThreadPoolExecutor(16) as ex:
    problems = dict(zip((id(j) for j in q), ex.map(lambda j: page_problem(j["apply"]), q)))
gone = [j for j in q if problems[id(j)] == "dead"]
refused = [j for j in q if (problems[id(j)] or "").startswith("screened")]
if gone:
    with open(dead_file, "a") as fh:
        fh.writelines(norm(j["apply"]) + "\n" for j in gone)
    why["posting gone"] += len(gone)
if refused:
    with open(screened_file, "a") as fh:
        fh.writelines(f"{norm(j['apply'])}\t{problems[id(j)]}\n" for j in refused)
    why["apply page refuses sponsorship / needs citizenship"] += len(refused)
q = [j for j in q if not problems[id(j)]]

tiers = h1b_tiers(j["company"] for j in q)
for j in q:
    j["h1b"] = tiers.get(j["company"], "unknown")
# Highest fit score first; within a score, preferred titles first, then the strongest H-1B sponsors (when you need
# sponsorship), then highest posted pay, then jobs that don't post pay. Staffing / region / easy form only break remaining ties.
q.sort(key=lambda j: (-j["score"], not j["preferred"], TIER_RANK[j["h1b"]], -(j["pay"] or 0), not bool(STAFFING.search(j["company"])),
                      region_priority(j["location"]), not j["easy"]))
# company cap: keep the best COMPANY_CAP jobs per company (counting applications already submitted); staffing firms exempt
done, kept = recent_applications(), []
for j in q:
    key = co_key(j["company"])
    if key and not STAFFING.search(j["company"]):
        if done[key] >= COMPANY_CAP:
            why[f"company already has {COMPANY_CAP} applications in {CAP_DAYS} days"] += 1
            continue
        done[key] += 1
    kept.append(j)
q = kept


def mix(jobs):
    """Watchlist companies' jobs first, then the role sets mixed by role_set_weights (3:2:1), then titles in no set.
    The order above (score first) is kept inside each part."""
    rest = [j for j in jobs if not j["watchlist"]]
    sets = [[j for j in rest if j["role_set"] == i] for i in range(len(ROLE_SETS))]
    return ([j for j in jobs if j["watchlist"]] + interleave(sets, S["role_set_weights"])
            + [j for j in rest if j["role_set"] >= len(ROLE_SETS)])


# 2026-12-03: work the queue site group by site group (apply_order); inside a group the order above is kept.
# Sorted after the company cap so the cap still keeps each company's best-scoring jobs. Was: score order across all sites.
# 2026-12-06: inside a group, watchlist jobs first, then role sets mixed 3:2:1 (mix). Was: score order only.
q = [j for g in sorted(GROUP_RANK, key=GROUP_RANK.get) for j in mix([x for x in q if x["group"] == g])]
(HERE / "queue.json").write_text(json.dumps(q, indent=1))
print("skipped:", dict(why))
if NEED_SPONSORSHIP:
    print("h1b tiers:", dict(collections.Counter(j["h1b"] for j in q)))
print("by site, in apply order:", ", ".join(f"{LABELS[g]} {n}" for g, n in sorted(counts(q).items(), key=lambda x: GROUP_RANK[x[0]])))
if ROLE_SETS:
    print("by role set:", ", ".join(f"P{i + 1} {sum(j['role_set'] == i for j in q)}" for i in range(len(ROLE_SETS))),
          f"| watchlist {sum(j['watchlist'] for j in q)} | tailored resumes {sum(j['tailored'] for j in q)}")
print(f"TO APPLY: {len(q)}  ({sum(j['easy'] for j in q)} easy one-page forms)  showing top {min(SHOW, len(q))}")
for i, j in enumerate(q[:SHOW], 1):
    pay = f"${j['pay']/1000:.0f}k" if j["pay"] else "pay n/a"
    print(f"{i}. [{j['group']} {j['score']}{' tailored' if j['tailored'] else ''} {pay}{' easy' if j['easy'] else ''} h1b:{j['h1b']}] {j['title'][:55]} | {j['company']} | {(j['location'] or '')[:30]} | {j['apply']}")
