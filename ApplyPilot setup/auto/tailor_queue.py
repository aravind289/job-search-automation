#!/usr/bin/env python3
"""Tailor the resume for jobs that scored in tailor_score_band (default: 6), so they can be applied to.

  python3 tailor_queue.py                 -> tailors up to --limit jobs (default 5), within tailor_daily per day
  python3 tailor_queue.py --dry-run       -> one job: shows the checks, saves the text under <tailored_dir>/ready/, records nothing
  python3 tailor_queue.py --status        -> what has been tailored, kept and rejected

2026-12-06: added. Jobs scoring min_score (7) or more go out with your current resume; jobs in the band only go out
with a resume tailored to them. For each one (watchlist companies first, then role set priority, then score):
  1. Claude Sonnet rewrites the base resume with the kit's tailoring rules (resume_tools/tailor_rules.py), on your plan
  2. fact check: any number not in the base resume, or a job-post term the base resume doesn't have, gets one retry
     asking Claude to remove it; still there -> rejected
  3. ATS check (ats_check.py with the job post): the tailored version must score at least as well as the base
  4. PDF (to_pdf.py) in <tailored_dir>/ready/, recorded in tailored.json; build_queue.py then queues the job with that PDF
A rejected job is never retried and is not applied to. Run by ~/.applypilot/pipeline.sh after each scoring pass.
"""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(KIT / "resume_tools"))
from ats_check import check  # noqa: E402
from dashboard import resolve_company  # noqa: E402  (company column, link or description)
from check_facts import problems  # noqa: E402
from job_url import normalize as norm  # noqa: E402
from ro_db import open_ro  # noqa: E402
from sample_jds import TECH_TERMS, TERMS  # noqa: E402
from settings import SETTINGS as S, ROOT, role_set_rank, rx  # noqa: E402
from sponsorship import SPON  # noqa: E402
from tailor_rules import ASK, FIX, KIT_RULES, resume_from  # noqa: E402
from us_only import non_us_location  # noqa: E402

DB = Path.home() / ".applypilot" / "applypilot.db"
RECORD = HERE / "tailored.json"
OUT = ROOT / S["tailored_dir"] / "ready"  # 2026-12-07: tailored_dir in settings; file_resume.py moves it up on submission
LO, HI = (int(x) for x in S["tailor_score_band"])
SENIOR = rx(S["senior_title_pattern"])
SKIP_TITLE = rx(list(S["title_exclude"]) + list(S["title_exclude_levels"]))
SKILL_TERMS = {t.lower() for t in TERMS + TECH_TERMS}
MODEL = "sonnet"
BUDGET = 0.5  # USD-equivalent cap on any one Claude call


def today():
    return datetime.now(ZoneInfo(S["timezone"])).date().isoformat()


def load_record():
    return json.loads(RECORD.read_text()) if RECORD.exists() else {}


def lines_of(path):
    return {norm(l.strip()) for l in path.read_text().splitlines() if l.strip()} if path.exists() else set()


def stem(word):
    return re.sub(r"(es|s)$", "", word.lower().strip(".,;:()"))


def invented(base, tailored, jd):
    """Numbers and names in the tailored resume that the base resume doesn't support.
    Numbers: any new one. Names: only new ones the job post uses (copying the post's terms is the real risk; section
    headings, sentence starts and rewordings of base words are not flagged)."""
    nums, names = problems(base, tailored)
    low_base, low_jd = base.lower(), jd.lower()
    words_base = {stem(w) for w in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]*", base)}
    # 'Node.js Event' -> 'Node.js' and 'J2EE-style' -> 'J2EE' too
    names = list(dict.fromkeys(names + [w for n in names if re.search(r"[ -]", n) for w in re.split(r"[ -]+", n) if w]))
    headings = {l.strip() for l in tailored.splitlines() if l.strip().isupper()}
    flagged = [n for n in names if n not in headings and n.lower().strip(".") in low_jd and looks_like_skill(n)
               and not all(stem(w) in words_base or stem(w) in low_base for w in n.split())]
    flagged = [n for n in flagged if not any(n != f and n in re.split(r"[ -]+", f) for f in flagged)]  # not 'AI' and 'Generative AI'
    return nums + sorted(flagged)


def looks_like_skill(name):
    """A tool, skill or name rather than an ordinary word: several words, a capital or symbol inside the word
    (GraphQL, Node.js, C++), or a known skill term. 'Eager' or 'Frameworks' at a sentence start is not."""
    n = name.strip(".")
    return (" " in n or bool(re.search(r".[A-Z0-9+#.]", n)) or len(n) <= 3
            or any(n.lower() == t or n.lower() == t + "s" for t in SKILL_TERMS))


def claude_bin():
    for c in (shutil.which("claude"), Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")):
        if c and Path(c).exists():
            return str(c)
    sys.exit("claude not found: install Claude Code, or add it to the PATH the pipeline runs with.")


def ask_claude(prompt):
    """One Sonnet call with the tailoring rules and no tools. Returns (text, cost)."""
    with tempfile.TemporaryDirectory(prefix="tailor-") as d:
        p = subprocess.run([claude_bin(), "-p", "--model", MODEL, "--output-format", "json", "--no-session-persistence",
                            "--max-budget-usd", str(BUDGET), "--tools", "", "--disable-slash-commands",
                            "--append-system-prompt", KIT_RULES], input=prompt, cwd=d, capture_output=True, text=True,
                           timeout=600)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError(f"claude -p failed (exit {p.returncode}): {(p.stderr or p.stdout)[-300:]}")
    return out.get("result", ""), float(out.get("total_cost_usd") or 0)


def tailor(base, job, ask=ask_claude):
    """{'status': 'ready'|'rejected', 'text', 'reason', 'ats_base', 'ats', 'cost'} for one job (no files written)."""
    jd = job["description"]
    prompt = ASK.format(resume=base.strip(), jd=jd.strip())
    text, cost = ask(prompt)
    resume = resume_from(text)
    bad = invented(base, resume, jd) if resume else []
    if resume and bad:  # one retry, naming what to take out
        text, c2 = ask(prompt + "\n\n=== YOUR TAILORED VERSION ===\n<<<RESUME\n" + resume + "\nRESUME>>>\n\n"
                       + FIX.format(found=", ".join(bad)))
        cost += c2
        resume = resume_from(text)
        bad = invented(base, resume, jd) if resume else []
    out = {"text": resume, "cost": round(cost, 4), "ats_base": check(base, [job["title"]], [jd])["score"], "ats": None}
    if not resume:
        return {**out, "status": "rejected", "reason": "no resume in Claude's answer"}
    if bad:
        return {**out, "status": "rejected", "reason": "not in your resume: " + ", ".join(bad)}
    if len(resume.split()) > 1.15 * len(base.split()):
        return {**out, "status": "rejected", "reason": f"{len(resume.split())} words, over 15% longer than the base resume"}
    out["ats"] = check(resume, [job["title"]], [jd])["score"]
    if out["ats"] < out["ats_base"]:
        return {**out, "status": "rejected", "reason": f"ATS {out['ats']} is below the base resume's {out['ats_base']}"}
    return {**out, "status": "ready", "reason": ""}


def candidates(record):
    """Band jobs worth tailoring, best first: watchlist, then role set priority, then score, then newest."""
    tried, dead = lines_of(HERE / "tried.txt"), lines_of(HERE / "dead.txt")
    with open_ro(DB, 30) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM jobs WHERE fit_score BETWEEN ? AND ? AND applied_at IS NULL "
                         "AND full_description IS NOT NULL AND application_url IS NOT NULL AND application_url NOT IN ('', 'None')",
                         (LO, HI)).fetchall()
    jobs = []
    for r in rows:
        title = r["title"] or ""
        if norm(r["url"]) in record or norm(r["application_url"]) in tried | dead:
            continue
        if SENIOR.search(title) or SKIP_TITLE.search(title) or (S["us_only"] and non_us_location(r["location"])):
            continue
        if S["need_sponsorship"] and SPON.search(r["full_description"]):  # never pay to tailor a job you can't take
            continue
        jobs.append({"url": r["url"], "title": title, "company": resolve_company(r)[0], "score": r["fit_score"],
                     "description": r["full_description"], "apply": r["application_url"], "site": r["site"],
                     "found": r["discovered_at"] or ""})
    jobs.sort(key=lambda j: j["found"], reverse=True)  # newest first; the stable sort below keeps it for ties
    jobs.sort(key=lambda j: (j["site"] != "watchlist", role_set_rank(j["title"]), -j["score"]))
    return jobs


def slug(*parts):
    return "_".join(re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-")[:40] for p in parts if p)


def to_pdf(txt):
    p = subprocess.run([sys.executable, str(KIT / "resume_tools" / "to_pdf.py"), str(txt)], capture_output=True, text=True,
                       timeout=180)
    pdf = txt.with_suffix(".pdf")
    if not pdf.exists():
        raise RuntimeError(f"PDF not made: {(p.stderr or p.stdout).strip()[-200:]}")
    return pdf


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--limit", type=int, default=5, help="jobs to tailor this run (default 5)")
    ap.add_argument("--dry-run", action="store_true", help="tailor one job and show the checks; record nothing")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    record = load_record()
    if a.status:
        for k, v in sorted(record.items(), key=lambda kv: kv[1].get("date", "")):
            print(f"{v['date']} {v['status']:8} [{v['score']}] {v['title'][:50]} | {v['company']} | ATS {v.get('ats_base')}->{v.get('ats')}"
                  + (f" | {v['reason']}" if v.get("reason") else ""))
        return
    base_path = ROOT / Path(S["resumes"]["default"]).with_suffix(".txt")
    if not base_path.exists():
        sys.exit(f"Base resume text not found: {base_path}")
    base = base_path.read_text()
    done_today = sum(v.get("date") == today() for v in record.values())
    room = 1 if a.dry_run else min(a.limit, int(S["tailor_daily"]) - done_today)
    if room <= 0:
        print(f"tailor: daily limit of {S['tailor_daily']} reached")
        return
    jobs = candidates(record)[:room]
    print(f"tailor: {len(jobs)} job(s) scored {LO}-{HI} to tailor ({done_today} done today, limit {S['tailor_daily']})")
    OUT.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        try:
            r = tailor(base, j)
        except Exception as e:  # leave it untried, so the next pass can try again
            print(f"  ! {j['title'][:50]} | {j['company']}: {e}")
            continue
        name = Path(S["resumes"]["default"]).stem + "_" + slug(j["company"], j["title"])  # unique per job: one try each
        if (OUT / f"{name}.pdf").exists():  # same company and title, another posting
            name += "_" + hashlib.sha1(j["url"].encode()).hexdigest()[:6]
        entry = {"title": j["title"], "company": j["company"], "score": j["score"], "apply": j["apply"], "date": today(),
                 "status": r["status"], "reason": r["reason"], "ats_base": r["ats_base"], "ats": r["ats"], "cost": r["cost"],
                 "pdf": None}
        if r["text"]:
            txt = OUT / f"{'dry-run_' if a.dry_run else ''}{name}.txt"
            txt.write_text(r["text"] + "\n")
            if r["status"] == "ready" and not a.dry_run:
                try:
                    entry["pdf"] = str(to_pdf(txt))
                except Exception as e:
                    entry.update(status="rejected", reason=str(e))
        print(f"  {'+' if entry['status'] == 'ready' else '-'} [{j['score']}] {j['title'][:50]} | {j['company']} | "
              f"ATS {r['ats_base']}->{r['ats']} | ${r['cost']:.3f}" + (f" | {entry['reason']}" if entry["reason"] else ""))
        if a.dry_run:
            print(f"    dry run: text saved to {txt if r['text'] else '(none)'}; nothing recorded")
            continue
        record[norm(j["url"])] = entry
        RECORD.write_text(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
