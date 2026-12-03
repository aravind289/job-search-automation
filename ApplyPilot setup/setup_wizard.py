#!/usr/bin/env python3
"""Terminal setup interview: asks for your resume, roles, locations, gender/EEO and the common application answers,
then writes config/settings.json, profile.json, candidate_facts.json and searches.yaml from the templates.

Run it through start.py at the repo root (which offers Claude's /setup first). Re-running it shows your saved answers
as defaults, so you can change one thing and press Enter through the rest. Standard library only.
"""
# 2026-12-03: new. Before this, setup needed Claude Code (/setup) or editing the JSON files by hand.
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"
RESUMES = ROOT / "resumes"
DECLINE = "Decline to self-identify"


# ---------- pure helpers (tested) ----------

def split_list(s):
    """'a, b ,,c' -> ['a', 'b', 'c']"""
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def title_pattern(roles):
    """A case-insensitive pattern matching any of the role titles, with flexible spacing."""
    parts = [r"\s+".join(map(re.escape, r.lower().split())) for r in roles if r.strip()]
    return "|".join(parts)


def scan_keep_pattern(roles):
    """Scan-stage pattern: the distinctive words of each role (e.g. 'product manager' -> 'product manag')."""
    keep = []
    for r in roles:
        w = r.lower().split()
        stem = " ".join(w[-2:]) if len(w) >= 2 else (w[0] if w else "")
        stem = re.sub(r"(er|ers|ing)$", "", stem) if len(stem) > 6 else stem
        if stem and re.escape(stem) not in keep:
            keep.append(re.escape(stem))
    return "|".join(keep)


def location_pattern(place):
    """Pattern for one place: 'Remote' -> 'remote'; 'Austin, TX' -> '\\bAustin\\b'."""
    city = place.split(",")[0].strip()
    return "remote" if city.lower() == "remote" else r"\b" + re.escape(city) + r"\b"


def searches_yaml(template, roles, places):
    """searches.yaml text: the template with its queries and locations replaced by yours."""
    def block(name, lines):
        return f"{name}:\n" + "".join(lines) + "\n"
    q = [f'  - {{query: "{r}", tier: {1 if i < 3 else 2}}}\n' for i, r in enumerate(roles)]
    l = [f'  - {{location: "{p}", remote: {"true" if p.lower().startswith("remote") else "false"}}}\n' for p in places]
    out = re.sub(r"(?ms)^queries:\n.*?\n(?=\S|\Z)", lambda m: block("queries", q), template, count=1)
    return re.sub(r"(?ms)^locations:\n.*?\n(?=\S|\Z)", lambda m: block("locations", l), out, count=1)


def build_files(a, examples):
    """(settings, profile, facts) dicts from the answers `a`, starting from the example templates."""
    settings = dict(examples["settings"])
    profile = json.loads(json.dumps(examples["profile"]))
    facts = json.loads(json.dumps(examples["candidate_facts"]))
    roles, places = a["roles"], a["locations"]
    settings.update({
        "timezone": a["timezone"], "daily_target": int(a["daily_target"]), "gmail_address": a["email"],
        "title_exclude": a["title_exclude"], "title_exclude_levels": a["title_exclude_levels"],
        "excluded_companies": a["excluded_companies"], "salary_minimum": int(a["salary_minimum"] or 0),
        "us_only": a["us_only"], "need_sponsorship": a["need_sponsorship"],
        "preferred_title_pattern": title_pattern(roles[:1]) or settings.get("preferred_title_pattern", ""),
        "region_priority": [location_pattern(p) for p in places],
        "scan_title_keep": scan_keep_pattern(roles),
        "resumes": {"default": a["resume"], "variants": a.get("variants", [])},
    })
    p = profile["personal"]
    p.update({"full_name": a["full_name"], "preferred_name": a["first_name"], "email": a["email"], "phone": a["phone"],
              "address": a["address"], "city": a["city"], "province_state": a["state"], "country": a["country"],
              "postal_code": a["zip"], "linkedin_url": a["linkedin"], "portfolio_url": a["portfolio"], "password": ""})
    profile["work_authorization"] = {"legally_authorized_to_work": "Yes" if a["authorized"] else "No",
                                     "require_sponsorship": "Yes" if a["need_sponsorship"] else "No",
                                     "work_permit_type": a["visa"]}
    profile["availability"].update({"earliest_start_date": a["start_date"],
                                    "available_for_full_time": "Yes",
                                    "available_for_contract": "Yes" if "contract" in a["employment_type"].lower() else "No"})
    profile["compensation"].update({"salary_expectation": int(a["salary"] or 0), "salary_range_min": int(a["salary_low"] or 0),
                                    "salary_range_max": int(a["salary_high"] or 0)})
    profile["experience"].update({"years_of_experience_total": int(a["years"] or 0), "education_level": a["degree"],
                                  "current_title": a["current_title"], "current_job_title": a["current_title"],
                                  "current_company": a["current_company"], "target_role": roles[0] if roles else ""})
    profile["skills_boundary"]["tools"] = a["skills"]
    profile["resume_facts"].update({"preserved_companies": [a["current_company"]], "preserved_school": a["school"],
                                    "real_metrics": a["highlights"]})
    profile["eeo_voluntary"] = {"gender": a["gender"], "race_ethnicity": a["race"], "veteran_status": a["veteran"],
                                "disability_status": a["disability"]}
    city_state = ", ".join(x for x in (a["city"], a["state"]) if x)
    facts.update({
        "name": a["full_name"], "first_name": a["first_name"], "email": a["email"], "phone": a["phone"],
        "location": city_state + (f" ({a['relocation']})" if a["relocation"] else ""), "zip": a["zip"],
        "linkedin": a["linkedin"], "current_role": f"{a['current_title']} at {a['current_company']}",
        "experience": f"{a['years']}+ years", "education": f"{a['degree']}, {a['school']}",
        "highlights": a["highlights"], "skills": a["skills"], "never_say": a["never_say"],
        "resume_to_attach": a["resume"], "answers_confirmed": bool(a.get("confirmed")),
    })
    ans = facts["answers"]
    ans.update({
        "work_authorization": "Yes, I'm authorized to work in the US." if a["authorized"] else "No",
        "sponsorship": ("Yes, I will need visa sponsorship now or in the future." if a["need_sponsorship"]
                        else "No, I don't need sponsorship now or in the future."),
        "visa_status": a["visa"], "employment_type": a["employment_type"],
        "salary": f"${int(a['salary'] or 0):,} (range ${int(a['salary_low'] or 0):,}-${int(a['salary_high'] or 0):,}), or within your posted range",
        "notice": a["notice"], "earliest_start_date": a["start_date"], "relocation": a["relocation"],
        "work_arrangement": a["arrangement"], "travel": a["travel"], "years_experience": str(a["years"]),
        "highest_education": a["degree"], "languages": a["languages"], "gender": a["gender"],
    })
    for k in ("age_18_or_over", "previously_employed_here", "referred_by", "non_compete", "government_employee",
              "security_clearance", "background_check", "drug_test", "drivers_license", "how_heard", "sms_consent",
              "pronouns"):
        ans[k] = a["common"][k]
    return settings, profile, facts


# ---------- terminal interview ----------

def ask(q, default=""):
    """One question; Enter keeps the default."""
    shown = f" [{default}]" if default not in ("", None) else ""
    try:
        v = input(f"  {q}{shown}: ").strip()
    except EOFError:
        v = ""
    return v or str(default or "")


def yes(q, default=True):
    """Yes/no question."""
    v = ask(q + (" (Y/n)" if default else " (y/N)")).lower()
    return default if not v else v.startswith("y")


def choose(q, options, default):
    """Pick one of numbered options; returns the option text."""
    print(f"  {q}")
    for i, o in enumerate(options, 1):
        print(f"    {i}. {o}")
    v = ask("Number", options.index(default) + 1 if default in options else 1)
    return options[int(v) - 1] if v.isdigit() and 1 <= int(v) <= len(options) else default


def load_json(name, example_ok=True):
    """config/<name>.json if it exists, else the example (or {} when example_ok is False); comments stripped."""
    p = CONFIG / f"{name}.json"
    src = p if p.exists() else CONFIG / f"{name}.example.json"
    if src != p and not example_ok:
        return {}
    d = json.loads(src.read_text())
    return {k: v for k, v in d.items() if not k.startswith("_")}


def resume_text(path):
    """Plain text of a resume: Word/RTF via macOS textutil, PDF via pdftotext, else the clipboard."""
    if path.suffix.lower() in (".txt", ".md"):
        return path.read_text(errors="replace")
    if path.suffix.lower() in (".docx", ".doc", ".rtf") and shutil.which("textutil"):
        r = subprocess.run(["textutil", "-convert", "txt", "-stdout", str(path)], capture_output=True, text=True)
        if r.stdout.strip():
            return r.stdout
    if path.suffix.lower() == ".pdf" and shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
        if r.stdout.strip():
            return r.stdout
    if shutil.which("pbpaste"):
        print("  I can't read that file type here. Open your resume, select all (Cmd+A), copy (Cmd+C), then come back.")
        input("  Press Enter once it's copied... ")
        return subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
    sys.exit("Save a plain-text copy of your resume (resume.txt) and give that path instead.")


def get_resume(prev):
    """Ask for the resume, copy it into resumes/, write the .txt copy, run the ATS check. Returns the relative path."""
    print("\n1. Your resume")
    while True:
        raw = ask("Drag your resume file (PDF or Word) here, or type its path", prev if (ROOT / prev).exists() else "")
        path = Path(raw.strip().strip("'\"").replace("\\ ", " ")).expanduser()
        path = path if path.is_absolute() else (ROOT / path)
        if path.is_file():
            break
        print("  File not found, try again.")
    RESUMES.mkdir(exist_ok=True)
    dest = RESUMES / ("resume" + path.suffix.lower())
    if path.resolve() != dest.resolve():
        shutil.copy2(path, dest)
    txt = dest.with_suffix(".txt")
    if not (txt.exists() and path.resolve() == dest.resolve()):
        txt.write_text(resume_text(path))
    print(f"  Saved {dest.relative_to(ROOT)} and a text copy for scoring.")
    return str(dest.relative_to(ROOT))


def ats_review(resume_rel, roles):
    """Print the ATS score and fixes for the base resume."""
    sys.path.insert(0, str(ROOT / "resume_tools"))
    from ats_check import check
    result = check((ROOT / resume_rel).with_suffix(".txt").read_text(errors="replace"), roles)
    print(f"\n  ATS check of your resume: {result['score']}/100")
    for name, _, mx, fix in result["checks"]:
        if mx and fix:
            print(f"   - {name}: {fix}")
    if result["score"] >= 85:
        print("   Looks ATS-friendly.")
    print("  Tip: Claude's /setup does a deeper review and can write a tailored version for each type of role,\n"
          "  checked so nothing is added that isn't in your resume. Each version is sent to the matching job titles.")


def interview():
    """Ask every question, read it back, and write the config files."""
    examples = {n: json.loads((CONFIG / f"{n}.example.json").read_text()) for n in ("settings", "profile", "candidate_facts")}
    # your saved answers are offered as defaults; the templates' fictional person is not (except filter settings)
    s, prof, facts = load_json("settings"), load_json("profile", False), load_json("candidate_facts", False)
    per, ans = prof.get("personal", {}), facts.get("answers", {})
    ex_per = examples["profile"]["personal"]
    d = lambda v, ex=None: "" if v == ex else v  # don't offer the template's fictional values as defaults
    a = {}
    print("\nSetup: about 10 minutes. Press Enter to keep the value in [brackets].")

    a["resume"] = get_resume(s.get("resumes", {}).get("default", ""))

    print("\n2. Contact (used on application forms)")
    a["full_name"] = ask("Full name", d(per.get("full_name"), ex_per["full_name"]))
    a["first_name"] = ask("Preferred first name", d(per.get("preferred_name"), ex_per["preferred_name"]) or a["full_name"].split(" ")[0])
    a["email"] = ask("Email you apply with", d(per.get("email"), ex_per["email"]))
    a["phone"] = ask("Phone", d(per.get("phone"), ex_per["phone"]))
    a["address"] = ask("Street address (optional)", d(per.get("address"), ex_per["address"]))
    a["city"] = ask("City", d(per.get("city"), ex_per["city"]))
    a["state"] = ask("State", d(per.get("province_state"), ex_per["province_state"]))
    a["zip"] = ask("ZIP / postal code", d(per.get("postal_code"), ex_per["postal_code"]))
    a["country"] = ask("Country", per.get("country") or "United States")
    a["linkedin"] = ask("LinkedIn URL", d(per.get("linkedin_url"), ex_per["linkedin_url"]))
    a["portfolio"] = ask("Portfolio or GitHub URL (optional)", per.get("portfolio_url", ""))

    print("\n3. Jobs you want")
    a["roles"] = split_list(ask("Every job title to apply for, comma-separated (e.g. Product Manager, Product Owner)",
                                ", ".join(re.findall(r'query: "([^"]+)"', (CONFIG / "searches.yaml").read_text()))
                                if (CONFIG / "searches.yaml").exists() else ""))
    a["title_exclude_levels"] = split_list(ask("Levels to skip, as words (comma-separated)",
                                               ", ".join(x.replace("\\b", "") for x in s.get("title_exclude_levels", []))))
    a["title_exclude_levels"] = [r"\b" + re.escape(x) + r"\b" for x in a["title_exclude_levels"]]
    a["title_exclude"] = [r"\b" + re.escape(x) + r"\b" for x in split_list(ask(
        "Title words to never apply to (comma-separated, optional)", ", ".join(x.replace("\\b", "") for x in s.get("title_exclude", []))))]
    a["excluded_companies"] = split_list(ask("Companies to avoid (comma-separated, optional)", ", ".join(s.get("excluded_companies", []))))

    print("\n4. Locations")
    a["locations"] = split_list(ask("Where you'd work, most preferred first (e.g. Remote, Austin TX, United States)",
                                    ", ".join(re.findall(r'location: "([^"]+)"', (CONFIG / "searches.yaml").read_text()))
                                    if (CONFIG / "searches.yaml").exists() else "Remote, United States"))
    a["us_only"] = yes("US jobs only?", s.get("us_only", True))
    tz = s.get("timezone") or ""
    if not tz and Path("/etc/localtime").is_symlink():
        tz = str(Path("/etc/localtime").resolve()).split("zoneinfo/")[-1]
    a["timezone"] = ask("Time zone", tz or "America/New_York")

    print("\n5. Work authorization")
    a["authorized"] = yes("Are you legally authorized to work in the US?", prof.get("work_authorization", {}).get("legally_authorized_to_work", "Yes") == "Yes")
    a["need_sponsorship"] = yes("Will you need visa sponsorship now or in the future (e.g. F-1 OPT, H-1B)?", bool(s.get("need_sponsorship")))
    a["visa"] = ask("Visa or permit type (optional, e.g. F-1 STEM OPT)", ans.get("visa_status", "")) if a["need_sponsorship"] else ""

    print("\n6. Experience and education")
    ex_exp, exp = examples["profile"]["experience"], prof.get("experience", {})
    a["current_title"] = ask("Current or latest job title", d(exp.get("current_title"), None))
    a["current_company"] = ask("Current or latest company", d(exp.get("current_company"), ex_exp["current_company"]))
    a["years"] = ask("Years of relevant experience", exp.get("years_of_experience_total", ""))
    a["degree"] = choose("Highest degree", ["High school", "Associate's Degree", "Bachelor's Degree", "Master's Degree", "PhD"],
                         exp.get("education_level", "Bachelor's Degree"))
    a["school"] = ask("School for that degree", d(prof.get("resume_facts", {}).get("preserved_school"), "Example University"))
    a["languages"] = ask("Languages", ans.get("languages", "English (fluent)"))

    print("\n7. Pay and availability")
    comp = prof.get("compensation", {})
    a["salary"] = ask("Salary you'd ask for (yearly, numbers only)", comp.get("salary_expectation", ""))
    a["salary_low"] = ask("Range low", comp.get("salary_range_min", ""))
    a["salary_high"] = ask("Range high", comp.get("salary_range_max", ""))
    a["salary_minimum"] = ask("Skip jobs whose posted top pay is below (0 = don't skip)", s.get("salary_minimum", 0))
    a["employment_type"] = choose("Job types", ["Full-time only", "Full-time or W2 contract", "Full-time or any contract"],
                                  "Full-time or W2 contract")
    a["notice"] = ask("Notice period", ans.get("notice", "2 weeks' notice."))
    a["start_date"] = ask("Earliest start date", ans.get("earliest_start_date", "Two weeks after an offer"))
    a["relocation"] = ask("Relocation", ans.get("relocation", "Open to relocation"))
    a["arrangement"] = ask("Remote / hybrid / on-site", ans.get("work_arrangement", "Remote, hybrid or on-site"))
    a["travel"] = ask("Travel you'd accept", ans.get("travel", "Up to 25%"))

    print("\n8. Gender and voluntary EEO questions (forms always offer 'Decline')")
    eeo = prof.get("eeo_voluntary", {})
    a["gender"] = choose("Gender", ["Male", "Female", "Non-binary", DECLINE], eeo.get("gender", DECLINE))
    a["race"] = ask("Race / ethnicity", eeo.get("race_ethnicity", DECLINE))
    a["veteran"] = choose("Veteran status", ["I am not a protected veteran", "I am a protected veteran", DECLINE], eeo.get("veteran_status", DECLINE))
    a["disability"] = choose("Disability", ["No, I don't have a disability", "Yes, I have a disability", DECLINE], eeo.get("disability_status", DECLINE))

    print("\n9. Questions most applications ask (Enter keeps the usual answer)")
    common = {}
    for key, q, default in [
        ("age_18_or_over", "Are you 18 or older?", "Yes"),
        ("previously_employed_here", "Worked for the company before? (answered per company; default)", "No"),
        ("referred_by", "Referred by an employee? (default)", "No"),
        ("non_compete", "Bound by a non-compete?", "No"),
        ("government_employee", "Current or former government employee?", "No"),
        ("security_clearance", "Security clearance", "None"),
        ("background_check", "OK with a background check?", "Yes, I consent to a background check."),
        ("drug_test", "OK with a drug test?", "Yes"),
        ("drivers_license", "Driver's license?", "Yes"),
        ("how_heard", "How did you hear about the job?", "Job board"),
        ("sms_consent", "Recruiting texts OK?", "Yes, for recruiting messages only"),
        ("pronouns", "Pronouns (optional)", ""),
    ]:
        common[key] = ask(q, ans.get(key) or default)
    a["common"] = common

    print("\n10. Facts the agents may quote (copy them from your resume, numbers exactly as written)")
    old = [h for h in facts.get("highlights", []) if "Replace with" not in h and "Add one line" not in h]
    if old and yes(f"Keep your {len(old)} saved highlights?", True):
        a["highlights"] = old
    else:
        a["highlights"] = []
        print("  One per line; empty line to finish.")
        while True:
            h = ask(f"Highlight {len(a['highlights']) + 1}")
            if not h:
                break
            a["highlights"].append(h)
    a["skills"] = split_list(ask("Skills and tools (comma-separated)", ", ".join(facts.get("skills", []))))
    a["never_say"] = split_list(ask("Words or claims the agents must never use (optional)",
                                    ", ".join(x for x in facts.get("never_say", []) if not x.startswith("words or claims"))))
    a["daily_target"] = ask("Applications per day you're aiming for", s.get("daily_target", 25))

    ats_review(a["resume"], a["roles"])

    print("\nRead-back:")
    for label, v in [("Name", a["full_name"]), ("Email / phone", f"{a['email']} / {a['phone']}"),
                     ("Roles", ", ".join(a["roles"])), ("Locations", ", ".join(a["locations"])),
                     ("Authorized / sponsorship", f"{'Yes' if a['authorized'] else 'No'} / {'needs sponsorship' if a['need_sponsorship'] else 'no sponsorship'}"),
                     ("Pay", f"${a['salary']} (skip below ${a['salary_minimum']})"), ("Gender", a["gender"]),
                     ("Start / notice", f"{a['start_date']} / {a['notice']}"), ("Highlights", len(a["highlights"]))]:
        print(f"  {label}: {v}")
    a["confirmed"] = yes("Is everything here correct? (No saves it unconfirmed; agents won't apply until you confirm)", True)

    settings, profile, cfacts = build_files(a, examples)
    CONFIG.mkdir(exist_ok=True)
    (CONFIG / "settings.json").write_text(json.dumps({**{k: v for k, v in examples["settings"].items() if k.startswith("_")}, **settings}, indent=2))
    (CONFIG / "profile.json").write_text(json.dumps(profile, indent=2))
    (CONFIG / "candidate_facts.json").write_text(json.dumps(cfacts, indent=2))
    (CONFIG / "searches.yaml").write_text(searches_yaml((CONFIG / "searches.example.yaml").read_text(), a["roles"], a["locations"]))
    env = CONFIG / "env.txt"
    if not env.exists():
        shutil.copy(CONFIG / "env.example.txt", env)
    print("\nSaved your answers in 'ApplyPilot setup/config/'.")
    if not re.search(r"^(GEMINI|GROQ|OPENROUTER)_API_KEY=\S+", env.read_text(), re.M):
        print("\nLast step: job scoring needs one free AI key. Get one at https://aistudio.google.com/apikey (Gemini)\n"
              "or https://console.groq.com/keys (Groq), then paste it after GEMINI_API_KEY= or GROQ_API_KEY= in:\n"
              f"  {env}\n(Don't paste keys into a chat.)")
        subprocess.run(["open", "-e", str(env)], check=False) if sys.platform == "darwin" else None
        input("Press Enter when the key is saved... ")


if __name__ == "__main__":
    interview()
