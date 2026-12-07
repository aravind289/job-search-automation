#!/usr/bin/env python3
"""Workday sign-in for the apply agent: what kind of sign-in page it's on, the job-site login, and which companies
already have an account. Only used when "workday_signin" -> "enabled" is true in config/settings.json.

  python3 workday_login.py status                  -> is it on, is a password set (never prints the password)
  python3 workday_login.py page <url>              -> sso | workday | other
                                                      sso = Google / Microsoft / Okta / Auth0: never signed in to
  python3 workday_login.py login <apply url>       -> JSON: email, company account key, has_account (no password)
  python3 workday_login.py mark <apply url> <created|signed_in|failed> [note]
  python3 workday_login.py gmail "<company>"       -> Gmail search link for that company's newest Workday verification email
  python3 workday_login.py code < email.txt        -> JSON: the verification code and/or link found in the email's text

Each company's Workday site has its own accounts; the ones made or used are listed in auto/workday_accounts.json
(gitignored). The password is WORKDAY_PASSWORD in config/env.txt: use one you don't use anywhere else.
"""
# 2026-12-04: new. Workday jobs used to stop at the sign-in page as WAITING - needs you.
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from settings import CONFIG, SETTINGS, profile  # noqa: E402
from site_groups import WORKDAY  # noqa: E402

ACCOUNTS = HERE / "workday_accounts.json"
ENV = CONFIG / "env.txt"
# single sign-on providers: signing in there would use the person's real Google / Microsoft / work identity
SSO_HOSTS = ("accounts.google.com", "login.microsoftonline.com", "login.live.com", "login.windows.net",
             "okta.com", "oktapreview.com", "okta-emea.com", "auth0.com")
OUTCOMES = ("created", "signed_in", "failed")
# a code follows one of these words within a few characters: "Your verification code is 482913", "Passcode: K7Q2M9"
CODE_NEAR = re.compile(r"(?:verification|security|one[- ]time|confirmation|access)?\s*(?:code|passcode|password|otp|pin)\b"
                       r"[^A-Za-z0-9\n]{0,25}(?:is|:)?[^A-Za-z0-9\n]{0,10}([A-Za-z0-9]{4,10})\b", re.I)
CODE_WORDS = {"is", "for", "from", "will", "below", "expires", "here", "and", "that", "this", "your", "the"}
VERIFY_LINK = re.compile(r"https?://[^\s\"'<>)\]]*(?:verify|verification|activate|confirm|emailtoken|token=)[^\s\"'<>)\]]*", re.I)


def options():
    """The workday_signin settings, with defaults filled in."""
    return {"enabled": False, "create_accounts": True, "email_codes_from_gmail": True, **SETTINGS.get("workday_signin", {})}


def password(env=ENV):
    """WORKDAY_PASSWORD from config/env.txt, or ''."""
    try:
        m = re.search(r"^WORKDAY_PASSWORD=(.*)$", env.read_text(), re.M)
    except OSError:
        return ""
    return m.group(1).strip().strip("\"'") if m else ""


def page_kind(url):
    """'sso' for a single sign-on provider, 'workday' for a company's Workday site, else 'other'."""
    host = (urlparse(url or "").hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in SSO_HOSTS):
        return "sso"
    return "workday" if WORKDAY.search(url or "") else "other"


def tenant(url):
    """The company's Workday account key: accounts are shared by every job on the same company site.
    acme.wd5.myworkdayjobs.com/... -> acme.wd5.myworkdayjobs.com; wd5.myworkdaysite.com/recruiting/acme/... -> wd5.myworkdaysite.com/acme"""
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    if not WORKDAY.search(url or ""):
        return ""
    parts = [p for p in u.path.split("/") if p]
    if host.endswith(("myworkdaysite.com", "myworkday.com")) and "recruiting" in parts[:-1]:
        return f"{host}/{parts[parts.index('recruiting') + 1].lower()}"
    return host


def load_accounts(path=ACCOUNTS):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def mark(url, outcome, note="", path=ACCOUNTS):
    """Remember what happened signing in to this company's Workday site."""
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {', '.join(OUTCOMES)}")
    key = tenant(url)
    if not key:
        raise ValueError(f"not a Workday link: {url}")
    accounts = load_accounts(path)
    old = accounts.get(key, {})
    now = datetime.now(ZoneInfo(SETTINGS["timezone"])).isoformat(timespec="seconds")
    accounts[key] = {"status": outcome, "updated": now, "note": note,
                     # once made, an account stays made even if a later sign-in fails
                     "created": old.get("created") or (now if outcome == "created" else "")}
    path.write_text(json.dumps(accounts, indent=1, sort_keys=True))
    return accounts[key]


def login(url, path=ACCOUNTS, env=ENV):
    """What the agent needs on this company's Workday sign-in page. Raises if automatic sign-in isn't set up."""
    opt = options()
    if not opt["enabled"]:
        raise RuntimeError('Automatic Workday sign-in is off ("workday_signin" -> "enabled" in config/settings.json).')
    key = tenant(url)
    if not key:
        raise RuntimeError(f"Not a Workday link: {url}")
    pw = password(env)
    email = opt.get("email") or (profile().get("personal") or {}).get("email", "")  # 2026-12-07: workday_signin.email
    if not pw or not email:
        raise RuntimeError("Set WORKDAY_PASSWORD in config/env.txt and personal.email in config/profile.json.")
    acct = load_accounts(path).get(key, {})
    return {"email": email, "password": pw, "account": key, "has_account": bool(acct.get("created")),
            "last": acct.get("status", ""), "create_accounts": bool(opt["create_accounts"]),
            "email_codes_from_gmail": bool(opt["email_codes_from_gmail"])}


def gmail_search(company, email=""):
    """Gmail link that searches the last hour for this company's Workday verification email, in the account `email`."""
    words = " ".join(w for w in re.findall(r"[A-Za-z0-9&]+", company or "") if w.lower() not in {"inc", "llc", "corp", "co", "ltd"})
    who = f'(workday OR myworkday OR "{words}")' if words else "(workday OR myworkday)"
    q = f"newer_than:1h {who} (verify OR verification OR code OR activate OR confirm)"
    account = f"?authuser={quote(email)}" if email else "0"
    return f"https://mail.google.com/mail/u/{account}#search/{quote(q)}"


def find_code(text):
    """The verification code and link in a verification email's text: {"code": str|"", "link": str|""}."""
    text = text or ""
    code = ""
    for m in CODE_NEAR.finditer(text):
        c = m.group(1)
        # codes have a digit (482913, K7Q2M9); skip words like "below" that follow "code"
        if c.lower() not in CODE_WORDS and re.search(r"\d", c):
            code = c
            break
    if not code:
        alone = re.findall(r"(?<![\d$.,:/-])\b(\d{6})\b(?![\d.,:/-])", text)  # a lone 6-digit number
        code = alone[0] if len(set(alone)) == 1 else ""
    link = next((u.rstrip(".,;") for u in VERIFY_LINK.findall(text)), "")
    return {"code": code, "link": link}


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "status":
        opt = options()
        try:  # 2026-12-07: what auto/workday_signin_bot.py needs
            gmail = bool(re.search(r"^GMAIL_APP_PASSWORD=\S", ENV.read_text(), re.M))
        except OSError:
            gmail = False
        print(json.dumps({**opt, "password_set": bool(password()), "gmail_app_password_set": gmail,
                          "accounts": len(load_accounts())}))
    elif cmd == "page" and len(argv) == 2:
        print(page_kind(argv[1]))
    elif cmd == "login" and len(argv) == 2:
        try:
            # 2026-12-07: the password stays out of the agent's context; workday_signin_bot.py types it
            print(json.dumps({k: v for k, v in login(argv[1]).items() if k != "password"}))
        except RuntimeError as e:
            sys.exit(str(e))
    elif cmd == "mark" and len(argv) in (3, 4):
        try:
            print(json.dumps(mark(argv[1], argv[2], argv[3] if len(argv) == 4 else "")))
        except ValueError as e:
            sys.exit(str(e))
    elif cmd == "gmail" and len(argv) == 2:
        print(gmail_search(argv[1], (profile().get("personal") or {}).get("email", "")))
    elif cmd == "code" and len(argv) == 1:
        found = find_code(sys.stdin.read())
        print(json.dumps(found))
        sys.exit(0 if found["code"] or found["link"] else 1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
