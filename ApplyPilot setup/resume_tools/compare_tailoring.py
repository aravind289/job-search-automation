#!/usr/bin/env python3
"""Compare two ways of tailoring the base resume to one job post: the kit's own rules (from /setup) and the
job-application-optimizer skill (.claude/skills/). Each run is a fresh `claude -p` in an empty temporary folder.

  python3 compare_tailoring.py --jd job.txt                      -> 3 runs each on Sonnet
  python3 compare_tailoring.py --jd job.txt --model haiku --runs 1 --roles "Software Engineer"

For every run it records tokens (input, cache, output), the cost Claude Code reports (on a subscription that's the
API-equivalent price, not a bill), time, the ATS score (ats_check.py with the job post), the share of the job post's
keywords in the resume, and numbers or names that aren't in the base resume (check_facts.py).
Uses your Claude plan. Results, including each tailored resume, go to resumes/comparisons/<time>/ (gitignored).
"""
# 2026-12-06: new, to decide whether the skill earns its tokens.
import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
REPO = KIT.parent
SKILL = REPO / ".claude" / "skills" / "job-application-optimizer"
sys.path.insert(0, str(HERE))
from ats_check import check, has  # noqa: E402
from check_facts import problems  # noqa: E402
from sample_jds import TECH_TERMS, TERMS  # noqa: E402

# the tailoring rules /setup gives Claude (.claude/commands/setup.md, section 3, step 2)
KIT_RULES = ("You tailor resumes. Rewrite the base resume for the job: a headline and summary aimed at the role, the most "
             "relevant bullets first, wording that matches the job post's terms where the base resume genuinely supports "
             "them, and skills reordered. Keep every employer, title, date, school and number exactly as in the base. "
             "Do not add experience, tools, results or responsibilities that aren't in the base resume. Keep it to one "
             "page if the base is one page.")
ASK = """Tailor my resume to the job posting below. Only use facts that are in my resume: keep every employer, title, date, school and number exactly as written, and don't add experience, tools, results or responsibilities I don't have.
End with the complete tailored resume as plain text (no tables or markdown; '•' for bullets), between a line containing only <<<RESUME and a line containing only RESUME>>>.

=== MY RESUME ===
{resume}

=== JOB POSTING ===
{jd}"""
METHODS = {
    "without skill": {"prefix": "", "skill": False},
    "with skill": {"prefix": "Use the job-application-optimizer skill. ", "skill": True},
}


def run_once(method, prompt, model, budget):
    """One `claude -p` run in a fresh empty folder. Returns Claude Code's JSON result plus wall time."""
    with tempfile.TemporaryDirectory(prefix="tailor-") as d:
        cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--no-session-persistence",
               "--max-budget-usd", str(budget)]
        if METHODS[method]["skill"]:
            shutil.copytree(SKILL, Path(d) / ".claude" / "skills" / SKILL.name)
            cmd += ["--tools", "Skill,Read", "--allowedTools", "Skill Read"]
        else:
            cmd += ["--tools", "", "--disable-slash-commands", "--append-system-prompt", KIT_RULES]
        start = time.time()
        # prompt on stdin: --allowedTools takes several values and would swallow a trailing prompt argument
        p = subprocess.run(cmd, input=METHODS[method]["prefix"] + prompt, cwd=d, capture_output=True, text=True,
                           timeout=900)
        took = time.time() - start
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError(f"{method}: claude -p failed (exit {p.returncode}): {(p.stderr or p.stdout)[-500:]}")
    out["_seconds"] = round(took, 1)
    return out


def resume_from(text):
    """The tailored resume between the markers, else ''."""
    m = re.search(r"<<<RESUME\s*\n(.*?)\n\s*RESUME>>>", text or "", re.S)
    return m.group(1).strip() if m else ""


def jd_keywords(jd):
    """Known skill and job-post terms that appear in this job post."""
    return [t for t in dict.fromkeys(TERMS + TECH_TERMS) if has(jd.lower(), t)]


def measure(base, tailored, jd, roles):
    """ATS score, job-post keyword coverage, invented numbers and names, words."""
    terms = jd_keywords(jd)
    hits = [t for t in terms if has(tailored.lower(), t)]
    nums, names = problems(base, tailored)
    return {"ats": check(tailored, roles, [jd])["score"], "jd_keywords": round(100 * len(hits) / len(terms)) if terms else 0,
            "missing_keywords": [t for t in terms if t not in hits], "new_numbers": nums, "new_names": names,
            "words": len(tailored.split())}


def usage(out):
    u = out.get("usage") or {}
    cache_w, cache_r = u.get("cache_creation_input_tokens", 0) or 0, u.get("cache_read_input_tokens", 0) or 0
    return {"input": (u.get("input_tokens", 0) or 0) + cache_w + cache_r, "cache_read": cache_r,
            "output": u.get("output_tokens", 0) or 0, "cost": out.get("total_cost_usd") or 0.0,
            "turns": out.get("num_turns", 0), "seconds": out["_seconds"]}


def table(rows):
    cols = ["method", "run", "input tokens", "of which cached", "output tokens", "cost $", "seconds", "ATS", "job-post keywords %",
            "new numbers", "new names", "words"]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jd", required=True, help="the job post as a text file")
    ap.add_argument("--resume", default=str(KIT / "resumes" / "resume.txt"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--roles", default="", help="job titles for the ATS check (default: the first line of the job post)")
    ap.add_argument("--budget", type=float, default=2.0, help="stop any single run that would cost more than this (USD)")
    a = ap.parse_args()
    if not SKILL.is_dir():
        sys.exit(f"Skill not found: {SKILL}")
    base, jd = Path(a.resume).read_text(), Path(a.jd).read_text()
    roles = [r.strip() for r in (a.roles or jd.strip().splitlines()[0]).split(",") if r.strip()]
    out_dir = KIT / "resumes" / "comparisons" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir.mkdir(parents=True)
    prompt = ASK.format(resume=base.strip(), jd=jd.strip())

    b = measure(base, base, jd, roles)
    rows = [{"method": "base resume (no tailoring)", "run": "-", "input tokens": 0, "of which cached": 0, "output tokens": 0,
             "cost $": 0, "seconds": 0, "ATS": b["ats"], "job-post keywords %": b["jd_keywords"], "new numbers": 0,
             "new names": 0, "words": b["words"]}]
    detail = {"model": a.model, "roles": roles, "base": b, "runs": []}
    for i in range(1, a.runs + 1):
        for method in METHODS:  # alternate so a slow or busy moment doesn't land on one method only
            print(f"run {i}/{a.runs}: {method}...", flush=True)
            out = run_once(method, prompt, a.model, a.budget)
            text = out.get("result", "")
            tailored = resume_from(text)
            slug = method.replace(" ", "_")
            (out_dir / f"{slug}_{i}_full.md").write_text(text)
            (out_dir / f"{slug}_{i}_resume.txt").write_text(tailored)
            u = usage(out)
            m = measure(base, tailored, jd, roles) if tailored else None
            detail["runs"].append({"method": method, "run": i, **u, "metrics": m, "error": out.get("is_error")})
            rows.append({"method": method, "run": i, "input tokens": u["input"], "of which cached": u["cache_read"],
                         "output tokens": u["output"], "cost $": round(u["cost"], 4), "seconds": u["seconds"],
                         "ATS": m["ats"] if m else "no resume", "job-post keywords %": m["jd_keywords"] if m else "-",
                         "new numbers": len(m["new_numbers"]) if m else "-", "new names": len(m["new_names"]) if m else "-",
                         "words": m["words"] if m else "-"})

    avg = []
    for method in METHODS:
        rs = [r for r in rows[1:] if r["method"] == method and isinstance(r["ATS"], int)]
        if rs:
            mean = lambda k: round(statistics.mean(r[k] for r in rs), 4 if k == "cost $" else 1)
            avg.append({"method": f"**{method} (average)**", "run": len(rs),
                        **{k: mean(k) for k in ("input tokens", "of which cached", "output tokens", "cost $", "seconds", "ATS",
                                                "job-post keywords %", "new numbers", "new names", "words")}})
    report = (f"# Resume tailoring: kit rules vs job-application-optimizer skill\n\nModel: {a.model} · runs per method: {a.runs} · "
              f"job titles for ATS: {', '.join(roles)}\n\n## Averages\n\n{table([rows[0]] + avg)}\n\n## Every run\n\n{table(rows)}\n\n"
              "## Invented facts (numbers or names not in the base resume)\n\n"
              + "\n".join(f"- {r['method']} {r['run']}: numbers {r['metrics']['new_numbers'] or 'none'}; "
                          f"names {r['metrics']['new_names'] or 'none'}" for r in detail["runs"] if r["metrics"])
              + "\n\n## Job-post keywords still missing\n\n"
              + "\n".join(f"- {r['method']} {r['run']}: {', '.join(r['metrics']['missing_keywords']) or 'none'}"
                          for r in detail["runs"] if r["metrics"]) + "\n")
    (out_dir / "report.md").write_text(report)
    (out_dir / "results.json").write_text(json.dumps(detail, indent=1))
    print("\n" + report + f"\nSaved in {out_dir}")


if __name__ == "__main__":
    main()
