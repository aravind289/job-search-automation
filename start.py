#!/usr/bin/env python3
"""Start here:  python3 start.py

First run: asks the setup questions (your resume, the jobs you want, locations, gender/EEO and the answers most
application forms need), with Claude Code's /setup if you have it, or right here in the terminal.
After that: checks Chrome, Claude Code and the Claude in Chrome extension, then asks whether to run a session:
find and score jobs, build the queue (grouped by site), open the next tabs, or let Claude apply in Chrome.
"""
# 2026-12-03: new single entry point for people who clone the kit.
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KIT = ROOT / "ApplyPilot setup"
sys.path.insert(0, str(KIT))
VENV = Path.home() / ".applypilot-venv" / "bin" / "applypilot"
CHROME = Path("/Applications/Google Chrome.app")


def config_problems():
    """Missing setup items, from check_config.py."""
    import check_config
    return check_config.problems()


def yes(q, default=True):
    """Yes/no question."""
    try:
        v = input(f"{q} {'(Y/n)' if default else '(y/N)'}: ").strip().lower()
    except EOFError:
        v = ""
    return default if not v else v.startswith("y")


def run(cmd, **kw):
    """Run a command in the kit folder, showing it first."""
    print("\n$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    return subprocess.run(cmd, cwd=kw.pop("cwd", KIT), **kw).returncode


def setup():
    """Ask the setup questions until check_config passes."""
    print("Welcome! Before anything runs, I need a few details for your application rulebook:\n"
          "your resume, the jobs you want, where, your gender/EEO answers and the questions most forms ask.\n")
    if shutil.which("claude"):
        print("1. Set up with Claude (recommended): it reads your resume, scores it for ATS, suggests fixes,\n"
              "   and can write a tailored resume for each type of role.\n2. Answer the questions here in the terminal.")
        if input("Choose 1 or 2 [1]: ").strip() != "2":
            os.execvp("claude", ["claude", "/setup"])
    import setup_wizard
    setup_wizard.interview()


def preflight():
    """What a session needs: Chrome, Claude Code, the Claude in Chrome extension, ApplyPilot installed."""
    ok = True
    print("\nChecking what a session needs:")
    has_chrome = CHROME.exists() or bool(shutil.which("google-chrome"))
    print(f"  {'ok ' if has_chrome else 'missing'}  Google Chrome" + ("" if has_chrome else " -> https://www.google.com/chrome/"))
    ok &= has_chrome
    has_claude = bool(shutil.which("claude"))
    print(f"  {'ok ' if has_claude else 'missing'}  Claude Code" + ("" if has_claude else " -> https://claude.com/claude-code (needed for Claude to apply; opening tabs works without it)"))
    print("  ?    Claude in Chrome extension: install from https://claude.ai/chrome and sign in with the same Claude account")
    if VENV.exists():
        print("  ok   Job scanner (ApplyPilot)")
    else:
        print("  missing  Job scanner (ApplyPilot) -> installed by setup.sh into ~/.applypilot-venv")
        if yes("Install it now? It installs Python packages into ~/.applypilot-venv and copies your settings to ~/.applypilot", False):
            ok &= run(["bash", "setup.sh"]) == 0
        else:
            ok = False
    return ok, has_claude


def signin_note():
    """What Claude will and won't do on sign-in pages, from workday_signin in config/settings.json."""
    from settings import SETTINGS
    if SETTINGS.get("workday_signin", {}).get("enabled"):
        return ("Workday sign-in is on: Claude signs in to (or creates) each company's Workday account with your\n"
                "profile email and WORKDAY_PASSWORD, and reads verification emails in a Gmail tab. It never signs in through\n"
                "Google/Microsoft/Okta or solves CAPTCHAs; those tabs are left open for you, marked WAITING - needs you.")
    return ("Claude never signs up, types passwords or solves CAPTCHAs: those tabs are left open for you, marked\n"
            "WAITING - needs you. To let it sign in to Workday, turn on workday_signin in config/settings.json.")


def session(has_claude):
    """Menu of what to run."""
    while True:
        print("\nWhat would you like to do?\n"
              "  1. Find and score new jobs (free AI keys; can take an hour or more)\n"
              "  2. Build the apply queue, grouped by site (Glassdoor -> Workday first)\n"
              "  3. Open the next group of jobs as Chrome tabs (you apply, or let Claude take them)\n"
              "  4. Let Claude apply in Chrome (uses your Claude plan)\n"
              "  5. Open the dashboard\n"
              "  6. Workday dry run: Claude signs in and fills Workday jobs but stops before Submit\n"
              "  q. Quit")
        c = input("Choose [2]: ").strip().lower() or "2"
        if c == "1":
            run(["bash", "-c", f'source "{VENV.parent}/activate" && applypilot run --validation lenient'])
        elif c == "2":
            run([sys.executable, "build_queue.py", "15"], cwd=KIT / "auto")
        elif c == "3":
            run([sys.executable, "open_tabs.py"], cwd=KIT / "auto")
        elif c == "4":
            if not has_claude:
                print("Install Claude Code first: https://claude.com/claude-code")
                continue
            print("Keep Chrome open with the Claude in Chrome extension signed in. " + signin_note())
            os.execvp("claude", ["claude", "--chrome", "/apply"])
        elif c == "5":
            run([sys.executable, "dashboard.py"])
        elif c == "6":
            if not has_claude:
                print("Install Claude Code first: https://claude.com/claude-code")
                continue
            print("Claude fills Workday jobs and leaves each one on its review page, marked WAITING - needs you,\n"
                  "for you to check and submit. " + signin_note())
            os.execvp("claude", ["claude", "--chrome", "/apply workday dry-run"])
        elif c in ("q", "quit", "exit"):
            return


def main():
    problems = config_problems()
    if problems:
        setup()
        problems = config_problems()
        if problems:
            print("\nSetup isn't finished yet:")
            for p in problems:
                print(f"  - {p['file']}" + (f" -> {p['field']}" if p["field"] else "") + f": {p['issue']}")
            print("Run python3 start.py again to continue where you left off.")
            sys.exit(1)
    facts = json.loads((KIT / "config" / "candidate_facts.json").read_text())
    print(f"\nSetup is complete for {facts.get('first_name') or facts.get('name')}.")
    if not yes("Now that we have all the details, do you want us to run a session?", True):
        print("Any time: python3 start.py")
        return
    ok, has_claude = preflight()
    if not ok:
        print("\nFix the missing items above, then run python3 start.py again.")
        sys.exit(1)
    session(has_claude)


if __name__ == "__main__":
    main()
