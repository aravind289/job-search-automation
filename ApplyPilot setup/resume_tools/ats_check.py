#!/usr/bin/env python3
"""Quick ATS check of a plain-text resume: a 0-100 score and a list of fixes. Free and local; no AI.

  python3 ats_check.py resumes/resume.txt
  python3 ats_check.py resumes/resume.txt --roles "Product Manager,Product Owner"
  python3 ats_check.py resumes/resume.txt --jd job1.txt --jd job2.txt     -> also checks terms from real job posts
  python3 ats_check.py resumes/resume.txt --json

What an applicant-tracking system needs: text it can read, contact details at the top, standard section names,
the job titles you're applying for, the terms in the job posts, and results with numbers. This checks those.
It can't see the layout: tables, columns, text boxes and icons in the PDF can still confuse an ATS, so keep the
PDF single-column. For a deeper review and per-role versions, run /setup (or ask Claude to "review my resume").
"""
# 2026-12-03: new. /setup and the terminal wizard (start.py) run it on the base resume and suggest fixes.
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sample_jds import TECH_TERMS, TERMS  # noqa: E402

SECTIONS = {
    "summary": r"summary|profile|about me",
    "experience": r"experience|employment|work history",
    "education": r"education",
    "skills": r"skills|competencies|tools",
}
BULLET = re.compile(r"^\s*([-*•▪●–]|\d+\.)\s+", re.M)
NUMBER = re.compile(r"\d[\d,.]*\s*(%|\+|x\b|k\b|m\b|million|users|hours|days)?|\$\s?\d", re.I)


def has(text, term):
    """Term appears as a word start in text (so "ai" doesn't match "email")."""
    return bool(re.search(r"\b" + re.escape(term), text))


def headings(text):
    """Lines that look like section headings (short, mostly capitals or ending in a colon)."""
    out = []
    for line in text.splitlines():
        s = line.strip().rstrip(":")
        if 2 < len(s) < 40 and (s.isupper() or line.strip().endswith(":")):
            out.append(s.lower())
    return out


def check(text, roles=(), jds=()):
    """{'score': 0-100, 'checks': [(name, points, max, fix-or-None)]} for one resume text."""
    checks = []
    words = len(text.split())
    low = text.lower()
    top = "\n".join(text.splitlines()[:8]).lower()

    def add(name, ok_points, max_points, fix):
        checks.append((name, ok_points, max_points, None if ok_points >= max_points else fix))

    add("Readable text", 10 if words >= 150 else 0, 10,
        "The text could not be read. Save the resume as a text-based PDF or Word file (not a scan or an image).")
    contact = sum([bool(re.search(r"[\w.+-]+@[\w-]+\.\w+", top)), bool(re.search(r"\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", top)),
                   "linkedin" in low])
    add("Contact details at the top", round(contact * 10 / 3), 10,
        "Put your email, phone and LinkedIn URL in the first lines, as plain text (not in a header, footer or icon).")
    heads = " | ".join(headings(text))
    missing = [s for s, p in SECTIONS.items() if not re.search(p, heads)]
    add("Standard section names", 15 - 4 * len(missing) if len(missing) < 4 else 0, 15,
        "Use plain headings an ATS knows: " + ", ".join(m.title() for m in missing) + ".")
    bullets = [l for l in text.splitlines() if BULLET.match(l)]
    with_numbers = [b for b in bullets if NUMBER.search(BULLET.sub("", b))]
    share = len(with_numbers) / len(bullets) if bullets else 0
    add("Results with numbers", min(20, round(share * 40)), 20,
        f"Only {len(with_numbers)} of {len(bullets)} bullets have a number. Add the real result (%, $, users, time saved) "
        "where you have it; never make one up.")
    add("Length", 10 if 350 <= words <= 900 else 5 if 250 <= words <= 1200 else 0, 10,
        f"{words} words. Aim for about 400-800 (one page early in your career, two at most).")
    dates = re.findall(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|\b\d{1,2}/\d{4}\b|\b(?:19|20)\d{2}\b", low)
    add("Dates on roles", 5 if len(dates) >= 2 else 0, 5, "Give each role a start and end date (for example Jan 2023 - Present).")
    if roles:
        found = [r for r in roles if r.strip() and r.strip().lower() in low]
        add("Target job titles in the resume", round(15 * len(found) / len(roles)), 15,
            "The titles you're applying for barely appear. Put the main one in your headline or summary, "
            "only where it truthfully describes your work: " + ", ".join(r for r in roles if r not in found) + ".")
    else:
        checks.append(("Target job titles in the resume", 0, 0, None))
    terms = TERMS
    if jds:
        jd = " ".join(jds).lower()
        terms = [t for t in dict.fromkeys(TERMS + TECH_TERMS) if has(jd, t)]
    hits = [t for t in terms if has(low, t)]
    share = len(hits) / len(terms) if terms else 1
    add("Job-post keywords", min(15, round(share * (15 if jds else 30))), 15,
        "Missing common terms" + (" from those job posts" if jds else "") + ": "
        + ", ".join(t for t in terms if t not in hits)[:300] + ". Add only the ones you've really done.")
    got = sum(c[1] for c in checks)
    out_of = sum(c[2] for c in checks)
    return {"score": round(100 * got / out_of) if out_of else 0, "checks": checks}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resume")
    ap.add_argument("--roles", default="", help="comma-separated job titles you're applying for")
    ap.add_argument("--jd", action="append", default=[], help="a job description saved as a text file (repeatable)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text = Path(a.resume).read_text(errors="replace")
    roles = [r.strip() for r in a.roles.split(",") if r.strip()]
    result = check(text, roles, [Path(p).read_text(errors="replace") for p in a.jd])
    if a.json:
        print(json.dumps(result, indent=1))
        return
    print(f"ATS score: {result['score']}/100")
    for name, got, mx, fix in result["checks"]:
        if mx:
            print(f"  {'ok ' if fix is None else 'fix'}  {name} ({got}/{mx})" + (f"\n       {fix}" if fix else ""))


if __name__ == "__main__":
    main()
