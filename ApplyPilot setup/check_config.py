#!/usr/bin/env python3
"""Is this checkout set up for its user? Lists every config file or field that is missing or still the example value.

  python3 check_config.py          -> human-readable list; exit 0 when ready, 1 when something is missing
  python3 check_config.py --json   -> the same as JSON (for Claude's /setup interview)
  python3 check_config.py --workday -> only what a single Workday test application needs (/workday-test):
                                      no job searches or scoring key, but automatic sign-in on and a password set
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"

# fields that must be filled in
PERSONAL = {
    "profile": ["personal.full_name", "personal.email", "personal.phone", "personal.city", "personal.province_state",
                "personal.country", "personal.postal_code", "work_authorization.legally_authorized_to_work",
                "work_authorization.require_sponsorship", "experience.current_title", "experience.current_company",
                "experience.years_of_experience_total", "resume_facts.preserved_school"],
    "candidate_facts": ["name", "first_name", "email", "phone", "location", "current_role", "experience", "education",
                        "highlights"],
    "settings": ["timezone", "gmail_address"],
}
# of those, the ones whose template value is a placeholder no real person has (name, contact, address, employer)
PLACEHOLDERS = {
    "profile": {"personal.full_name", "personal.email", "personal.phone", "personal.city", "personal.postal_code",
                "experience.current_company", "resume_facts.preserved_school"},
    "candidate_facts": {"name", "first_name", "email", "phone", "location", "current_role", "education", "highlights"},
    "settings": {"gmail_address"},
}
# answers almost every application form asks; each must be filled in (the rest of "answers" is optional)
REQUIRED_ANSWERS = ["work_authorization", "sponsorship", "employment_type", "salary", "notice", "earliest_start_date",
                    "relocation", "work_arrangement", "years_experience", "highest_education", "age_18_or_over",
                    "security_clearance", "how_heard"]


def get(d, path):
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def load(path):
    try:
        return json.loads(path.read_text()), None
    except FileNotFoundError:
        return None, "missing"
    except json.JSONDecodeError as e:
        return None, f"not valid JSON (line {e.lineno}: {e.msg})"


def role_set_problems(settings):
    """2026-12-06: role sets, the tailoring band and scan times (all optional) must be usable if given."""
    out, field = [], lambda f, issue: {"file": "config/settings.json", "field": f, "issue": issue}
    sets = settings.get("role_sets") or []
    if len(sets) > 3:
        out.append(field("role_sets", "at most three role sets"))
    for i, r in enumerate(sets):
        if not r.get("queries"):
            out.append(field(f"role_sets[{i}].queries", "no job titles to search for"))
        try:
            re.compile(r.get("title_pattern") or "")
            if not r.get("title_pattern"):
                out.append(field(f"role_sets[{i}].title_pattern", "empty"))
        except re.error as e:
            out.append(field(f"role_sets[{i}].title_pattern", f"not a valid pattern ({e})"))
        if r.get("resume") and not (ROOT / r["resume"]).is_file():
            out.append(field(f"role_sets[{i}].resume", f"resume not found: {r['resume']}"))
    band = settings.get("tailor_score_band")
    if band is not None and not (isinstance(band, list) and len(band) == 2 and all(isinstance(x, int) for x in band) and band[0] <= band[1]):
        out.append(field("tailor_score_band", "two whole scores, low then high, e.g. [6, 6]"))
    for t in settings.get("scan_times") or []:
        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(t)):
            out.append(field("scan_times", f"{t!r} is not HH:MM"))
    companies = CONFIG / "companies.json"
    if companies.exists():
        data, err = load(companies)
        if err:
            out.append({"file": "config/companies.json", "field": None, "issue": err})
    return out


def problems(workday=False):
    out = []
    for name, fields in PERSONAL.items():
        real, err = load(CONFIG / f"{name}.json")
        if err:
            out.append({"file": f"config/{name}.json", "field": None, "issue": err})
            continue
        example, _ = load(CONFIG / f"{name}.example.json")
        for f in fields:
            v = get(real, f)
            if v in (None, "", []):
                out.append({"file": f"config/{name}.json", "field": f, "issue": "empty"})
            elif example is not None and f in PLACEHOLDERS[name] and v == get(example, f):
                out.append({"file": f"config/{name}.json", "field": f, "issue": "still the example value"})
        if name == "candidate_facts":
            if any("Replace with" in str(h) for h in real.get("highlights", [])):
                out.append({"file": "config/candidate_facts.json", "field": "highlights", "issue": "still the example text"})
            answers = real.get("answers", {})
            for a in REQUIRED_ANSWERS:
                if not str(answers.get(a, "")).strip():
                    out.append({"file": "config/candidate_facts.json", "field": f"answers.{a}", "issue": "empty"})
            if real.get("answers_confirmed") is not True:
                out.append({"file": "config/candidate_facts.json", "field": "answers_confirmed",
                            "issue": "the application answers haven't been checked with you yet (set true after reviewing them)"})
        if name == "settings":
            try:
                from zoneinfo import ZoneInfo
                ZoneInfo(real.get("timezone", ""))
            except Exception:
                out.append({"file": "config/settings.json", "field": "timezone", "issue": "not a valid time zone name, e.g. America/Chicago"})
            resumes = real.get("resumes", {})
            default = resumes.get("default")
            if not default or not (ROOT / default).is_file():
                out.append({"file": "config/settings.json", "field": "resumes.default", "issue": f"resume file not found: {default}"})
            elif not (ROOT / default).with_suffix(".txt").is_file():
                out.append({"file": "config/settings.json", "field": "resumes.default",
                            "issue": f"needs a plain-text copy next to it: {Path(default).with_suffix('.txt')}"})
            for v in resumes.get("variants", []):
                if v.get("file") and not (ROOT / v["file"]).is_file():
                    out.append({"file": "config/settings.json", "field": "resumes.variants",
                                "issue": f"variant not found (remove it or add the file): {v['file']}"})
            out += role_set_problems(real)
    searches = CONFIG / "searches.yaml"
    if workday:
        pass  # a single Workday test doesn't search or score
    elif not searches.exists():
        out.append({"file": "config/searches.yaml", "field": None, "issue": "missing"})
    else:
        text = searches.read_text()
        example = (CONFIG / "searches.example.yaml").read_text() if (CONFIG / "searches.example.yaml").exists() else ""
        listed = lambda key, t: re.findall(rf"\{{\s*{key}:\s*\"?([^\",}}]+)", t)
        if not listed("query", text):
            out.append({"file": "config/searches.yaml", "field": "queries", "issue": "no job titles to search for"})
        elif listed("query", text) == listed("query", example):
            out.append({"file": "config/searches.yaml", "field": "queries", "issue": "still the example job titles"})
        if not listed("location", text):
            out.append({"file": "config/searches.yaml", "field": "locations", "issue": "no locations to search"})
        elif listed("location", text) == listed("location", example):
            out.append({"file": "config/searches.yaml", "field": "locations", "issue": "still the example locations"})
    env = CONFIG / "env.txt"
    if not env.exists():
        out.append({"file": "config/env.txt", "field": None, "issue": "missing"})
    elif workday:
        pass
    elif not re.search(r"^(GEMINI|GROQ|OPENROUTER)_API_KEY=\S+|^LLM_PROVIDER=claude-cli\s*$", env.read_text(), re.M):
        out.append({"file": "config/env.txt", "field": "API key",
                    "issue": "needs at least one key (Gemini or Groq are free), or LLM_PROVIDER=claude-cli to score with Claude"})
    settings, _ = load(CONFIG / "settings.json")
    if workday and settings is not None and not settings.get("workday_signin", {}).get("enabled"):
        out.append({"file": "config/settings.json", "field": "workday_signin.enabled", "issue": "set to true to test Workday sign-in"})
    if (workday or (settings or {}).get("workday_signin", {}).get("enabled")) and env.exists() \
            and not re.search(r"^WORKDAY_PASSWORD=\S+", env.read_text(), re.M):
        out.append({"file": "config/env.txt", "field": "WORKDAY_PASSWORD",
                    "issue": "automatic Workday sign-in is on but no password is set (or turn workday_signin off)"})
    return out


if __name__ == "__main__":
    found = problems(workday="--workday" in sys.argv)
    if "--json" in sys.argv:
        print(json.dumps({"ready": not found, "problems": found}, indent=1))
    elif not found:
        print("Ready for a Workday test: /workday-test <job url>" if "--workday" in sys.argv else "Config is complete. Next: bash setup.sh")
    else:
        print(f"Setup is not finished ({len(found)} item{'s' if len(found) != 1 else ''}):")
        for p in found:
            print(f"  - {p['file']}" + (f" -> {p['field']}" if p["field"] else "") + f": {p['issue']}")
        print("Fill these in (or run /setup in Claude Code), then run this check again.")
    sys.exit(0 if not found else 1)
