#!/usr/bin/env python3
"""Install the background jobs on this Mac (launchd): scheduled searches and the scoring pipeline.

  python3 install_schedule.py --print      -> shows what it would install; changes nothing
  python3 install_schedule.py              -> installs and starts both jobs
  python3 install_schedule.py --uninstall  -> stops and removes both jobs

2026-12-06: added. Run it after setup.sh (it needs ~/.applypilot-venv). It installs:
  <launchd_label>.scan   runs local-patches/scan.sh at each of scan_times (default 07:00 and 16:00, this Mac's clock):
                         watchlist companies, then the job boards. launchd runs a time missed while the Mac slept on wake.
  <launchd_label>        runs local-patches/pipeline.sh all the time: scores (P1 and watchlist first), tailors resumes for
                         jobs in tailor_score_band, and queues applications. It no longer searches on its own.
It also copies local-patches/scorer.py and us_only.py into ApplyPilot (originals kept as .orig), so scoring takes your
role sets in priority order. Applying itself is never scheduled: it runs only when you start /apply.
"""
import argparse
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(KIT))
from settings import SETTINGS as S  # noqa: E402

A = Path.home() / ".applypilot"
VENV = Path.home() / ".applypilot-venv"
AGENTS = Path.home() / "Library" / "LaunchAgents"
PATCHES = KIT / "local-patches"
# launchd starts jobs with a bare PATH; claude (scoring and tailoring) and sqlite3 must be found
PATH = ":".join([str(VENV / "bin"), str(Path.home() / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin",
                 "/usr/sbin", "/sbin"])


def times(values):
    """[(hour, minute)] from ["07:00", "16:00"]; raises on a bad time."""
    out = []
    for v in values:
        m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(v).strip())
        if not m:
            raise ValueError(f"scan_times: {v!r} is not HH:MM")
        out.append((int(m[1]), int(m[2])))
    return out


def plists(label, scan_times):
    """{filename: plist dict} for the pipeline and the scheduled scan."""
    logs = str(A / "logs")
    env = {"PATH": PATH, "HOME": str(Path.home())}
    return {
        f"{label}.plist": {"Label": label, "ProgramArguments": ["/bin/bash", str(A / "pipeline.sh")], "RunAtLoad": True,
                           "KeepAlive": True, "EnvironmentVariables": env,
                           "StandardOutPath": f"{logs}/launchd-pipeline.log", "StandardErrorPath": f"{logs}/launchd-pipeline.log"},
        f"{label}.scan.plist": {"Label": f"{label}.scan", "ProgramArguments": ["/bin/bash", str(A / "scan.sh")],
                                "StartCalendarInterval": [{"Hour": h, "Minute": m} for h, m in scan_times],
                                "EnvironmentVariables": env,
                                "StandardOutPath": f"{logs}/launchd-scan.log", "StandardErrorPath": f"{logs}/launchd-scan.log"},
    }


def package_dir():
    py = VENV / "bin" / "python"
    out = subprocess.run([str(py), "-c", "import applypilot, os; print(os.path.dirname(applypilot.__file__))"],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit("ApplyPilot isn't installed yet: run setup.sh first.")
    return Path(out.stdout.strip())


def launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--print", action="store_true", help="show what would be installed; change nothing")
    ap.add_argument("--uninstall", action="store_true")
    a = ap.parse_args()
    label, domain = S["launchd_label"], f"gui/{os.getuid()}"
    jobs = plists(label, times(S["scan_times"]))
    if a.uninstall:
        for name, p in jobs.items():
            launchctl("bootout", f"{domain}/{p['Label']}")
            (AGENTS / name).unlink(missing_ok=True)
        (A / "scan_times").unlink(missing_ok=True)
        print("Removed both background jobs. Scored jobs and your history are untouched.")
        return
    if a.print:
        for name, p in jobs.items():
            print(f"--- {AGENTS / name}\n{plistlib.dumps(p).decode()}")
        print(f"Also copies pipeline.sh and scan.sh to {A}, and scorer.py and us_only.py into ApplyPilot.")
        return
    if not (VENV / "bin" / "applypilot").exists() or not (A / "repo_path").exists():
        sys.exit("Run setup.sh first: it installs ApplyPilot and copies your settings to ~/.applypilot.")
    (A / "logs").mkdir(parents=True, exist_ok=True)
    for f in ("pipeline.sh", "scan.sh"):
        shutil.copy2(PATCHES / f, A / f)
    pkg = package_dir()
    for f, dest in (("scorer.py", pkg / "scoring" / "scorer.py"), ("us_only.py", pkg / "us_only.py")):
        if dest.exists() and not dest.with_name(dest.name + ".orig").exists():
            shutil.copy2(dest, dest.with_name(dest.name + ".orig"))
        shutil.copy2(PATCHES / f, dest)
    (A / "scan_times").write_text(" ".join(S["scan_times"]) + "\n")  # tells pipeline.sh not to search on its own
    AGENTS.mkdir(parents=True, exist_ok=True)
    for name, p in jobs.items():
        launchctl("bootout", f"{domain}/{p['Label']}")  # replace an older copy
        (AGENTS / name).write_bytes(plistlib.dumps(p))
        r = launchctl("bootstrap", domain, str(AGENTS / name))
        if r.returncode:
            sys.exit(f"launchctl couldn't load {name}: {r.stderr.strip()}")
    print(f"Installed. Searches at {', '.join(S['scan_times'])} (this Mac's clock); the pipeline is running now.")
    print(f"Logs: {A / 'logs'}/pipeline-YYYYMMDD.log   Stop: python3 \"{Path(__file__)}\" --uninstall")


if __name__ == "__main__":
    main()
