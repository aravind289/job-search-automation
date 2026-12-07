#!/usr/bin/env python3
"""Time, tokens and cost of each application, read from the Claude Code session that applied.

  python3 apply_report.py                  -> today's /apply sessions: one row per job, totals, saved to the CSV
  python3 apply_report.py --since 2026-12-01
  python3 apply_report.py --transcript <session .jsonl>

2026-12-07: added. Claude Code keeps every session as a transcript (~/.claude/projects/<folder>/<session>.jsonl) with
the tokens of each model call and a timestamp. A job runs from its successful `apply_control.py claim` to its
`record.sh` call; the model calls in between are that job's tokens. Calls outside a job (reading the brief, setup,
the final report) are counted as "between jobs". Rows go to Applications/apply_runs.csv (opens in Excel or Numbers),
one per job, replaced if the same session is read again.

Cost is the API price of those tokens. On a Claude subscription you don't pay per token; read it as how much of
your plan's usage the run took, compared between runs.
"""
import argparse
import csv
import json
import re
import shlex
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
import sys  # noqa: E402
sys.path.insert(0, str(KIT))
from settings import SETTINGS as S  # noqa: E402

PROJECTS = Path.home() / ".claude" / "projects"
OUT = KIT / "Applications" / "apply_runs.csv"
TAILORED = HERE / "tailored.json"
# USD per million tokens: input, output, cache read (API list prices, 2026-10). Cache writes cost 1.25x input
# (5-minute cache) or 2x input (1-hour cache).
PRICES = {"opus": (4.00, 20.00, 0.20), "sonnet": (2.00, 10.00, 0.20), "haiku": (0.10, 0.50, 0.01),
          "fable": (10.00, 50.00, 0.25)}
COLUMNS = ["date", "company", "title", "status", "resume", "started", "seconds", "model_calls", "input_tokens",
           "output_tokens", "cache_read_tokens", "cache_write_tokens", "cost_usd", "apply_url", "notes", "session"]
TZ = ZoneInfo(S["timezone"])


def price(model):
    for k, p in PRICES.items():
        if k in (model or ""):
            return p
    return PRICES["opus"]


def cost(model, u):
    pin, pout, pread = price(model)
    cc = u.get("cache_creation") or {}
    w1h = cc.get("ephemeral_1h_input_tokens", 0)
    w5m = cc.get("ephemeral_5m_input_tokens", u.get("cache_creation_input_tokens", 0) - w1h)
    return (u.get("input_tokens", 0) * pin + u.get("output_tokens", 0) * pout
            + u.get("cache_read_input_tokens", 0) * pread + w5m * pin * 1.25 + w1h * pin * 2) / 1e6


def when(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ)


def record_args(command):
    """(url, status, company, title, notes, resume) from a record.sh command, or None."""
    if "record.sh" not in command:
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    env = {w.split("=", 1)[0]: w.split("=", 1)[1] for w in words if re.match(r"^[A-Z_]+=", w)}
    i = next((n for n, w in enumerate(words) if w.endswith("record.sh")), None)
    if i is None:
        return None
    args = words[i + 1:] + [""] * 5
    return args[0], args[1], args[2], args[3], args[4], env.get("RESUME_FILE", "")


def final_resume(url, resume):
    """A tailored resume is renamed after submission (file_resume.py); report the name it has now."""
    if "/ready/" in resume and TAILORED.exists():
        for v in json.loads(TAILORED.read_text()).values():
            if v.get("apply") == url and v.get("pdf"):
                return Path(v["pdf"]).name
    return Path(resume).name if resume else "(base resume, not stated)"


def jobs_in(path):
    """[(job dict)] and the 'between jobs' totals for one session transcript."""
    seen_msgs, pending, jobs, current = set(), {}, [], None
    between = {"calls": 0, "cost": 0.0, "out": 0}
    for line in path.open():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            m = d.get("message") or {}
            ts = d.get("timestamp")
            if m.get("id") and m["id"] not in seen_msgs and m.get("usage"):
                seen_msgs.add(m["id"])
                u, c = m["usage"], cost(m.get("model"), m["usage"])
                tgt = current["usage"] if current else None
                if tgt is not None:
                    tgt["calls"] += 1
                    tgt["cost"] += c
                    for k, src in (("in", "input_tokens"), ("out", "output_tokens"), ("read", "cache_read_input_tokens"),
                                   ("write", "cache_creation_input_tokens")):
                        tgt[k] += u.get(src, 0)
                else:
                    between["calls"] += 1
                    between["cost"] += c
                    between["out"] += u.get("output_tokens", 0)
            for b in m.get("content") or []:
                if b.get("type") != "tool_use":
                    continue
                cmd = (b.get("input") or {}).get("command") or ""
                if "apply_control.py" in cmd and " claim" in cmd:
                    pending[b["id"]] = ts
                rec = record_args(cmd)
                if rec and current:
                    url, status, company, title, notes, resume = rec
                    current.update(url=url, status=status, company=company, title=title, notes=notes,
                                   resume=final_resume(url, resume), end=ts)
                    jobs.append(current)
                    current = None
        elif d.get("type") == "user":
            for b in (d.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                    text = json.dumps(b.get("content"))
                    if re.search(r'\\?"ok\\?":\s*true', text):
                        if current:  # claimed again before recording the last one
                            current.update(status="not recorded", end=current.get("last") or current["start"])
                            jobs.append(current)
                        current = {"start": pending.pop(b["tool_use_id"]), "session": path.stem, "company": "",
                                   "title": "", "url": "", "notes": "", "resume": "", "status": "",
                                   "usage": {"calls": 0, "cost": 0.0, "in": 0, "out": 0, "read": 0, "write": 0}}
        if current and d.get("timestamp"):
            current["last"] = d["timestamp"]
    if current:
        current.update(status="not recorded (session ended or still running)", end=current.get("last") or current["start"])
        jobs.append(current)
    return jobs, between


def sessions(since, transcript=None):
    if transcript:
        return [Path(transcript)]
    start = datetime.combine(since, datetime.min.time(), TZ).timestamp()
    found = []
    for p in PROJECTS.glob("*/*.jsonl"):
        text = p.read_text(errors="ignore") if p.stat().st_mtime >= start else ""
        # an apply session ran record.sh as a command; a session that only talks about it (this one) doesn't
        if '"command":' in text and "record.sh" in text and re.search(r'"command":\s*"[^"]*record\.sh', text):
            found.append(p)
    return sorted(found, key=lambda p: p.stat().st_mtime)


def row(j):
    s, e = when(j["start"]), when(j["end"])
    u = j["usage"]
    return {"date": s.date().isoformat(), "company": j["company"], "title": j["title"], "status": j["status"],
            "resume": j["resume"], "started": s.strftime("%H:%M:%S"), "seconds": int((e - s).total_seconds()),
            "model_calls": u["calls"], "input_tokens": u["in"], "output_tokens": u["out"],
            "cache_read_tokens": u["read"], "cache_write_tokens": u["write"], "cost_usd": round(u["cost"], 4),
            "apply_url": j["url"], "notes": j["notes"], "session": j["session"]}


def save(rows, sessions_read):
    old = []
    if OUT.exists():
        with OUT.open(newline="") as f:
            old = [r for r in csv.DictReader(f) if r.get("session") not in sessions_read]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(old + rows)


def fmt_secs(n):
    return f"{n // 60}m{n % 60:02d}s"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", type=date.fromisoformat, default=datetime.now(TZ).date())
    ap.add_argument("--transcript")
    a = ap.parse_args()
    paths = sessions(a.since, a.transcript)
    if not paths:
        print(f"No /apply sessions since {a.since}.")
        return
    rows, between = [], {"calls": 0, "cost": 0.0}
    for p in paths:
        js, b = jobs_in(p)
        rows += [row(j) for j in js]
        between["calls"] += b["calls"]
        between["cost"] += b["cost"]
    save(rows, {p.stem for p in paths})
    print(f"{'company':22} {'title':30} {'status':10} {'time':>7} {'calls':>5} {'out tok':>8} {'cost':>7}  resume")
    for r in rows:
        print(f"{r['company'][:22]:22} {r['title'][:30]:30} {r['status'][:10]:10} {fmt_secs(r['seconds']):>7} "
              f"{r['model_calls']:>5} {r['output_tokens']:>8} ${r['cost_usd']:>6.3f}  {r['resume']}")
    sub = [r for r in rows if r["status"] == "submitted"]
    total = sum(r["cost_usd"] for r in rows) + between["cost"]
    if rows:
        print(f"\n{len(rows)} job(s), {len(sub)} submitted. Average time per job {fmt_secs(sum(r['seconds'] for r in rows) // len(rows))}"
              + (f", per submission {fmt_secs(sum(r['seconds'] for r in sub) // len(sub))}" if sub else "") + ".")
    print(f"Cost (API prices): jobs ${sum(r['cost_usd'] for r in rows):.2f} + between jobs ${between['cost']:.2f} "
          f"= ${total:.2f}" + (f", ${total / len(sub):.2f} per submission" if sub else "") + ".")
    print(f"Saved to {OUT}")


if __name__ == "__main__":
    main()
