#!/usr/bin/env python3
"""Open queued jobs as Chrome tabs, site group by site group, so you (or Claude in Chrome) can work through them.

Usage: python3 open_tabs.py                  -> next tabs_per_group jobs of the first group that has any (apply_order)
       python3 open_tabs.py --group workday  -> only that group (glassdoor_workday, workday, glassdoor, linkedin, other_signin, other)
       python3 open_tabs.py --all-groups     -> tabs_per_group jobs from every group, in apply order
       python3 open_tabs.py --limit 5        -> at most 5 tabs per group
       python3 open_tabs.py --list           -> print what would open, open nothing
Free: reads auto/queue.json (run build_queue.py first) and skips jobs already tried, dead or claimed. Opening a tab
records nothing; a job counts only once record.sh logs it.
"""
# 2026-12-03: new. Lets someone open the day's jobs as tabs, Glassdoor/Workday first, without an agent.
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from job_url import normalize  # noqa: E402
from site_groups import GROUPS, LABELS, order_rank  # noqa: E402

CHROME = "/Applications/Google Chrome.app"


def handled(folder):
    """Normalized apply links already tried, dead or claimed, so they never open twice."""
    out = set()
    for name in ("tried.txt", "dead.txt"):
        f = folder / name
        if f.exists():
            out.update(normalize(l.strip()) for l in f.read_text().splitlines() if l.strip())
    try:
        import apply_control
        with apply_control.connect() as conn:
            out.update(normalize(r["url"]) for r in conn.execute("SELECT url FROM claims"))
    except Exception:
        pass
    return out


def pick(queue, skip, apply_order, per_group, group=None, all_groups=False):
    """[(group, [jobs])] to open: one group (the named one, or the first in apply_order with jobs) or every group."""
    rank = order_rank(apply_order)
    by_group, seen = {}, set()
    for j in queue:
        key = normalize(j.get("apply", ""))
        if not key or key in skip or key in seen:
            continue
        seen.add(key)
        by_group.setdefault(j.get("group", "other"), []).append(j)
    groups = [g for g in sorted(by_group, key=lambda g: rank.get(g, len(rank))) if not group or g == group]
    if not all_groups:
        groups = groups[:1]
    return [(g, by_group[g][:per_group]) for g in groups]


def open_in_chrome(urls):
    """Open the links as new tabs in Google Chrome (macOS)."""
    if not urls:
        return
    if sys.platform == "darwin" and Path(CHROME).exists():
        subprocess.run(["open", "-a", "Google Chrome", *urls], check=False)
    elif shutil.which("google-chrome"):
        subprocess.run(["google-chrome", *urls], check=False)
    else:
        sys.exit("Google Chrome not found. Install it from https://www.google.com/chrome/ and try again.")


def main():
    from settings import SETTINGS as S
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--group", choices=GROUPS)
    ap.add_argument("--all-groups", action="store_true")
    ap.add_argument("--limit", type=int, default=int(S.get("tabs_per_group", 10)))
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    try:
        queue = json.loads((HERE / "queue.json").read_text())
    except (OSError, ValueError):
        sys.exit("No queue yet. Run: python3 build_queue.py")
    plan = pick(queue, handled(HERE), S.get("apply_order"), max(1, args.limit), args.group, args.all_groups)
    if not plan:
        sys.exit("Nothing left to open" + (f" in {args.group}." if args.group else ". Run a scan, then build_queue.py."))
    for g, jobs in plan:
        print(f"\n{LABELS.get(g, g)}: {len(jobs)} tab{'s' if len(jobs) != 1 else ''}"
              + ("  (sign in once in the first tab; the rest reuse it)" if g in ("workday", "glassdoor_workday", "other_signin") else ""))
        for i, j in enumerate(jobs, 1):
            print(f"  {i}. [{j.get('score')}] {(j.get('title') or '')[:55]} | {j.get('company')} | resume: {Path(j.get('resume') or '').name}")
        if not args.list:
            open_in_chrome([j["apply"] for j in jobs])


if __name__ == "__main__":
    main()
