#!/usr/bin/env python3
"""After a submission: move a tailored resume out of <tailored_dir>/ready/ and name it after the company.

  python3 file_resume.py "<resume file>" "<company>" "<title>"   -> prints the path to log (moved, or unchanged)

2026-12-07: added; called by record.sh on "submitted". <tailored_dir>/ready/ holds tailored resumes waiting to be sent;
<tailored_dir>/ itself holds the ones sent, as <base resume name>_<company>_<title>_<date>.pdf (with the .txt beside it),
so you can see which resume went to which company. Resumes outside ready/ (your base resume) are left where they are.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from settings import ROOT, SETTINGS as S  # noqa: E402

READY = (ROOT / S["tailored_dir"] / "ready").resolve()
RECORD = HERE / "tailored.json"


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")[:40]


def sent_name(company, title, day):
    return "_".join(p for p in (Path(S["resumes"]["default"]).stem, slug(company), slug(title), day) if p)


def file_resume(path, company, title, day=None, ready=READY):
    """New path of the moved PDF, or the path unchanged when it isn't a waiting tailored resume."""
    pdf = Path(path).expanduser()
    if not path or not pdf.exists() or pdf.resolve().parent != Path(ready).resolve():
        return path
    day = day or datetime.now(ZoneInfo(S["timezone"])).date().isoformat()
    name = sent_name(company, title, day)
    dest = pdf.resolve().parent.parent / f"{name}.pdf"
    n = 2
    while dest.exists():
        dest = dest.with_name(f"{name}_{n}.pdf")
        n += 1
    pdf.rename(dest)
    txt = pdf.with_suffix(".txt")
    if txt.exists():
        txt.rename(dest.with_suffix(".txt"))
    return str(dest)


def update_record(old, new):
    if old == new or not RECORD.exists():
        return
    record = json.loads(RECORD.read_text())
    for v in record.values():
        if v.get("pdf") and Path(v["pdf"]).resolve() == Path(old).resolve():
            v["pdf"] = new
    RECORD.write_text(json.dumps(record, indent=1))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__.split("\n\n")[1])
    old, company, title = sys.argv[1:]
    new = file_resume(old, company, title)
    update_record(old, new)
    print(new)
