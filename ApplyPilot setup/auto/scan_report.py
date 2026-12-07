#!/usr/bin/env python3
"""Report on one scheduled scan: what it found, and every problem at the top.

  python3 scan_report.py --log <scan log> --start <ISO time the scan began> [--exit "<step>=<code>" ...]

2026-12-07: added; run by scan.sh after each scheduled scan. Writes Applications/runs/<date>_<time>.md and shows a
macOS notification ("problems" in the title when there were any). Free: reads the scan's log and the jobs database.
Problems are: a step that exited with an error, ERROR/Traceback lines (grouped, with counts and a plain reading),
job boards that blocked the search, and a scan that found no new jobs at all.
"""
import argparse
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from settings import ROOT, SETTINGS as S  # noqa: E402

DB = Path.home() / ".applypilot" / "applypilot.db"
OUT = ROOT / "Applications" / "runs"
TZ = ZoneInfo(S["timezone"])
SUMMARY = re.compile(r"^(watchlist: |glassdoor bridge: |checked \d+ unscored jobs)")
PROBLEM = re.compile(r"\bERROR\b|\bWARNING\b.*(CAPTCHA|rate-limit|blocked)|Traceback|Exception:|^Error\b")
# a plain reading of the problems seen most often
MEANING = [(r"429|CAPTCHA|rate-limit|blocked", "a job board blocked the search for now (too many requests); it is "
            "retried next scan"),
           (r"API error at offset .*HTTP Error 4(22|03)", "a company's Workday site refused the search (site changed or "
            "blocks scripts); its jobs are missed until fixed"),
           (r"PARSE_ERROR|Could not parse JSON", "a job board page could not be read (page layout changed)"),
           (r"status code 3\d\d", "a job board redirected the search (often a sign-in or bot check)"),
           (r"Traceback|Exception:", "a script crashed; see the log lines")]


def problem_key(line):
    """The line without times, numbers in counters and URLs, so repeats group together."""
    line = re.sub(r"^\S+ \S+ ", "", line)  # leading date and time
    line = re.sub(r"\d{2}:\d{2}:\d{2}[,.\d]*", "", line)
    line = re.sub(r"https?://\S+", "<url>", line)
    return re.sub(r"\s+", " ", line).strip()[:160]


def meaning(key):
    for pat, text in MEANING:
        if re.search(pat, key, re.I):
            return text
    return ""


def read_log(text):
    """(summary lines, Counter of problem lines)."""
    summary, problems = [], Counter()
    for line in text.splitlines():
        s = line.strip()
        if SUMMARY.match(s):
            summary.append(s)
        elif PROBLEM.search(s) and "Judge:" not in s:  # 'Judge: ... DROP' lines are normal filtering, not errors
            problems[problem_key(s)] += 1
    return summary, problems


def new_jobs(start_utc):
    """{site: count} of jobs added to the database since the scan began."""
    if not DB.exists():
        return {}
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    try:
        return dict(c.execute("SELECT site, COUNT(*) FROM jobs WHERE discovered_at >= ? GROUP BY site ORDER BY 2 DESC",
                              (start_utc,)).fetchall())
    finally:
        c.close()


def report(start, end, summary, problems, jobs, exits):
    failed = {k: v for k, v in exits.items() if v != 0}
    total = sum(jobs.values())
    lines = [f"# Scan {start:%Y-%m-%d %H:%M} ({int((end - start).total_seconds() // 60)} min)", ""]
    issues = [f"- **{step} failed** (exit code {code}): see the log" for step, code in failed.items()]
    if total == 0:
        issues.append("- **No new jobs found.** If this repeats, the job boards may be blocking the search or the "
                      "searches in searches.yaml are too narrow.")
    for key, n in problems.most_common(12):
        m = meaning(key)
        issues.append(f"- {n}× `{key}`" + (f": {m}" if m else ""))
    lines += ["## ⚠ Problems" if issues else "## Problems", ""] + (issues or ["None."]) + [""]
    top = list(jobs.items())
    lines += [f"## New jobs: {total}", ""] + [f"- {site}: {n}" for site, n in top[:10]]
    if len(top) > 10:
        lines.append(f"- {len(top) - 10} other sources: {sum(n for _, n in top[10:])}")
    lines.append("")
    lines += ["## Steps", ""] + [f"- {s}" for s in summary] + [""]
    lines += ["Scoring, tailoring and the apply queue run after this in ~/.applypilot/pipeline.sh; "
              "`python3 auto/build_queue.py 0` shows how many are ready to apply."]
    return "\n".join(lines) + "\n", len(issues), total


def notify(title, text):
    try:
        subprocess.run(["osascript", "-e", f'display notification "{text[:180]}" with title "{title}"'],
                       timeout=10, capture_output=True)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", required=True)
    ap.add_argument("--start", required=True, help="UTC ISO time the scan began")
    ap.add_argument("--exit", action="append", default=[], help="step=code, once per step")
    a = ap.parse_args()
    start = datetime.fromisoformat(a.start).astimezone(TZ)
    end = datetime.now(TZ)
    exits = {k: int(v) for k, v in (e.split("=", 1) for e in a.exit)}
    summary, problems = read_log(Path(a.log).read_text(errors="ignore") if Path(a.log).exists() else "")
    text, n_issues, total = report(start, end, summary, problems, new_jobs(a.start), exits)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{start:%Y-%m-%d_%H%M}.md"
    path.write_text(text)
    print(f"scan report: {total} new jobs, {n_issues} problem(s) -> {path}")
    notify(f"Job scan: {n_issues} problem(s)" if n_issues else "Job scan done",
           f"{total} new jobs. Report: Applications/runs/{path.name}")


if __name__ == "__main__":
    main()
