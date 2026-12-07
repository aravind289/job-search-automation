#!/usr/bin/env python3
"""Sign in to (or create) a company's Workday account in the apply Chrome, without the agent typing the password.

  python3 workday_signin_bot.py "<workday job or apply url>"           -> JSON result, see below
  python3 workday_signin_bot.py "<url>" --check                         -> opens the sign-in page and lists what it
                                                                           found; types nothing
  python3 workday_signin_bot.py --test-mail                             -> checks the Gmail app password (IMAP login)

2026-12-07: added. Claude in Chrome won't type passwords or verification codes into websites, even with permission,
so the agent stopped at every Workday sign-in. This script does that one step itself, with Playwright attached over
the Chrome DevTools port to the apply Chrome (auto/apply_chrome.sh: its own profile, port 9222, the Claude extension
installed in it). The agent clicks Apply, runs this, and carries on in the same tab once it says signed in.

  1. Finds the tab already on this company's Workday site (else opens the link), clicks Apply > Apply Manually.
  2. No account recorded for the company (auto/workday_accounts.json): Create Account with the sign-in email and
     WORKDAY_PASSWORD (config/env.txt), ticking only the account checkbox. "Already in use": signs in instead.
     Account recorded: signs in.
  3. Verification email: reads the newest Workday email from the last 15 minutes over IMAP (GMAIL_APP_PASSWORD in
     env.txt, read-only, nothing marked read), then opens the link or types the code, and signs in again if asked.
  4. Records the outcome with workday_login.mark.

Result JSON: {"result": "signed_in" | "created" | "sso_required" | "captcha" | "login_issue" | "not_workday",
"detail": "..."}; the password is never printed. Never: SSO, CAPTCHAs, "Forgot password", any other email.
The sign-in email is workday_signin.email in config/settings.json, else personal.email in profile.json.
"""
import argparse
import email
import email.utils
import imaplib
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV_PY = Path.home() / ".applypilot-venv" / "bin" / "python"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import workday_login as wl  # noqa: E402  (login details, tenant, mark, find_code, page_kind)
from settings import profile  # noqa: E402

CDP = "http://127.0.0.1:9222"
IMAP_HOST = "imap.gmail.com"
WAIT_MAIL = 180  # seconds to wait for a verification email
# Workday's own markers (data-automation-id), the same on every company's site
A = {"apply": '[data-automation-id="adventureButton"]', "manual": '[data-automation-id="applyManually"]',
     "with_email": '[data-automation-id="SignInWithEmailButton"], [data-automation-id="CreateAccountWithEmailButton"], '
                   'button:has-text("with email"), button:has-text("Continue with Email")', "email": 'input[data-automation-id="email"]',
     "password": 'input[data-automation-id="password"]', "verify": 'input[data-automation-id="verifyPassword"]',
     "create_link": '[data-automation-id="createAccountLink"]', "sign_in_link": '[data-automation-id="signInLink"]',
     "checkbox": 'input[data-automation-id="createAccountCheckbox"]',
     "create_submit": '[data-automation-id="createAccountSubmitButton"]',
     "sign_in_submit": '[data-automation-id="signInSubmitButton"]',
     "error": '[data-automation-id="errorMessage"], [role="alert"]',
     "flow": '[data-automation-id="applyFlowPage"], [data-automation-id="progressBar"]',
     "sign_in_box": '[data-automation-id="signInContent"]', "step": '[data-automation-id="progressBarActiveStep"]'}
# a challenge a person must solve; invisible reCAPTCHA and Workday's "noCaptchaWrapper" box don't count
CAPTCHA = ('iframe[src*="recaptcha"][src*="anchor"]:not([src*="size=invisible"]), iframe[src*="recaptcha"][title*="challenge"], '
           'iframe[src*="hcaptcha"]:not([src*="invisible"]), iframe[src*="challenges.cloudflare.com"]')
IN_USE = re.compile(r"already (in use|exists|registered)|account with this email", re.I)
VERIFY_TEXT = re.compile(r"verify your (email|account)|verification (email|code)|we('ve| have) sent|an email has been sent|"
                         r"check your email", re.I)


def env_value(name):
    try:
        m = re.search(rf"^{name}=(.*)$", wl.ENV.read_text(), re.M)
    except OSError:
        return ""
    return m.group(1).strip().strip("\"'") if m else ""


def sign_in_email():
    return wl.options().get("email") or (profile().get("personal") or {}).get("email", "")


# ---------- Gmail (IMAP, read-only) ----------

def mail_text(msg):
    parts = msg.walk() if msg.is_multipart() else [msg]
    plain, html = "", ""
    for p in parts:
        ctype = p.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        body = (p.get_payload(decode=True) or b"").decode(p.get_content_charset() or "utf-8", "ignore")
        if ctype == "text/plain":
            plain += body
        else:
            # keep link targets: they are the verification links
            html += re.sub(r"<a [^>]*href=\"([^\"]+)\"[^>]*>", r" \1 ", body)
    text = plain or re.sub(r"<[^>]+>", " ", html)
    return unescape(text)


def verification_mail(user, app_password, since, company, timeout=WAIT_MAIL, poll=15):
    """{"code", "link"} from the newest Workday email after `since` (UTC), waiting up to `timeout` seconds."""
    end = time.time() + timeout
    words = [w for w in re.findall(r"[A-Za-z0-9]+", company or "") if len(w) > 2][:2]
    while True:
        box = imaplib.IMAP4_SSL(IMAP_HOST)
        try:
            box.login(user, app_password)
            for folder in ("INBOX", "[Gmail]/Spam"):
                if box.select(f'"{folder}"', readonly=True)[0] != "OK":
                    continue
                # no quotes inside: the whole query is sent as one quoted IMAP string
                q = "newer_than:1h (workday OR myworkday" + "".join(f" OR {w}" for w in words) + ")"
                typ, data = box.uid("SEARCH", "X-GM-RAW", f'"{q}"')
                for uid in reversed((data[0] or b"").split()):
                    typ, msg_data = box.uid("FETCH", uid, "(BODY.PEEK[])")
                    msg = email.message_from_bytes(msg_data[0][1])
                    sent = email.utils.parsedate_to_datetime(msg.get("Date"))
                    if sent.tzinfo is None:
                        sent = sent.replace(tzinfo=timezone.utc)
                    if sent < since - timedelta(seconds=60):
                        continue
                    found = wl.find_code(mail_text(msg))
                    if found["code"] or found["link"]:
                        return found
        finally:
            try:
                box.logout()
            except Exception:
                pass
        if time.time() >= end:
            return {"code": "", "link": ""}
        time.sleep(poll)


# ---------- Workday pages ----------

def visible(page, sel, timeout=0):
    try:
        loc = page.locator(sel).first
        if timeout:
            loc.wait_for(state="visible", timeout=timeout)
        return loc.is_visible()
    except Exception:
        return False


def click(page, sel):
    """Workday often covers its buttons with a transparent 'click_filter' layer; click that when it's there."""
    loc = page.locator(sel).first
    label = (loc.get_attribute("aria-label") or loc.inner_text() or "").strip()
    cover = page.locator(f'[data-automation-id="click_filter"][aria-label="{label}"]') if label else None
    (cover.first if cover is not None and cover.count() else loc).click()


def signed_in(page):
    """In the application past its first step. The progress bar also shows on step 1, 'Create Account/Sign In'."""
    if not visible(page, A["flow"]) or visible(page, A["sign_in_box"]) or visible(page, A["email"]):
        return False
    try:
        step = page.locator(A["step"]).first.inner_text(timeout=1000)
    except Exception:
        step = ""
    return not re.search(r"sign in|create account", step, re.I)


def errors(page):
    try:
        return " ".join(t.strip() for t in page.locator(A["error"]).all_inner_texts() if t.strip())[:200]
    except Exception:
        return ""


def find_tab(browser, url):
    key = wl.tenant(url)
    for ctx in browser.contexts:
        for p in ctx.pages:
            if key and wl.tenant(p.url) == key:
                return p
    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    p = ctx.new_page()
    p.goto(url, wait_until="domcontentloaded")
    return p


def to_sign_in(page):
    """From a job page to the sign-in form. Returns 'flow' (already signed in), 'form', 'sso' or 'unknown'."""
    page.wait_for_load_state("domcontentloaded")
    visible(page, f'{A["flow"]}, {A["apply"]}', 6000)
    if signed_in(page):
        return "flow"
    if visible(page, A["apply"], 4000):
        click(page, A["apply"])
        if visible(page, A["manual"], 6000):
            click(page, A["manual"])
    for _ in range(20):
        if signed_in(page):
            return "flow"
        if visible(page, A["with_email"]):
            click(page, A["with_email"])
        if visible(page, A["email"]) or visible(page, A["create_link"]):
            return "form"
        if wl.page_kind(page.url) == "sso":
            return "sso"
        page.wait_for_timeout(500)
    return "unknown"


def email_form(page, seconds=10):
    """Wait for the email box, clicking 'Sign in with email' style buttons that some sites show first.
    2026-12-07: Worldpac's site shows those buttons and a Create Account link before the form."""
    for _ in range(seconds * 2):
        if visible(page, A["email"]):
            return True
        if visible(page, A["with_email"]):
            click(page, A["with_email"])
        page.wait_for_timeout(500)
    return visible(page, A["email"])


def fill_sign_in(page, user, pw):
    if visible(page, A["sign_in_link"]) and not visible(page, A["sign_in_submit"]):
        click(page, A["sign_in_link"])
    if not email_form(page):
        return "error: Workday sign-in form did not appear"
    page.locator(A["email"]).first.fill(user)
    page.locator(A["password"]).first.fill(pw)
    click(page, A["sign_in_submit"])
    return wait_after(page)


def fill_create(page, user, pw):
    # 'Sign in with email' first on some sites; the Create Account link is on the email form that opens
    if not visible(page, A["create_link"]) and not email_form(page):
        return "error: Workday create-account form did not appear"
    if visible(page, A["create_link"]):
        click(page, A["create_link"])
    if not visible(page, A["verify"], 8000):
        return "error: Workday create-account form did not appear"
    page.locator(A["email"]).first.fill(user)
    page.locator(A["password"]).first.fill(pw)
    page.locator(A["verify"]).first.fill(pw)
    box = page.locator(A["checkbox"])
    if box.count() and not box.first.is_checked():
        box.first.check(force=True)
    click(page, A["create_submit"])
    return wait_after(page)


def wait_after(page, seconds=15):
    """'flow', 'verify', 'captcha', 'in_use', 'error: ...' or 'unknown' after a submit."""
    for _ in range(seconds * 2):
        page.wait_for_timeout(500)
        if signed_in(page):
            return "flow"
        if visible(page, CAPTCHA):
            return "captcha"
        err = errors(page)
        if err:  # TD Bank shows "An email has been sent to you. Please verify your account." in the error box
            return "verify" if VERIFY_TEXT.search(err) else "in_use" if IN_USE.search(err) else f"error: {err}"
        try:
            if VERIFY_TEXT.search(page.locator("body").inner_text()[:4000]):
                return "verify"
        except Exception:
            pass
    return "unknown"


def verify(page, user, pw, company, since):
    app_pw = env_value("GMAIL_APP_PASSWORD")
    if not app_pw:
        return "error: verification email needed, but GMAIL_APP_PASSWORD is not set in config/env.txt"
    found = verification_mail(user, app_pw, since, company)
    if found["link"]:
        tab = page.context.new_page()
        tab.goto(found["link"], wait_until="domcontentloaded")
        tab.wait_for_timeout(3000)
        tab.close()
        page.bring_to_front()
        page.reload(wait_until="domcontentloaded")
        state = to_sign_in(page)
        return "flow" if state == "flow" else fill_sign_in(page, user, pw)
    if found["code"]:
        box = page.locator('input[autocomplete="one-time-code"], input[data-automation-id*="erification" i], '
                           'input[data-automation-id*="code" i]').first
        box.fill(found["code"])
        page.keyboard.press("Enter")
        return wait_after(page)
    return "error: no verification email arrived within 3 minutes"


def run(url, check=False):
    from playwright.sync_api import sync_playwright
    if wl.page_kind(url) != "workday":
        return {"result": "not_workday", "detail": url}
    info = wl.login(url)  # raises if sign-in is off or no password is set
    user, pw, company = sign_in_email(), info["password"], wl.tenant(url).split(".")[0]
    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(CDP)
        except Exception:
            return {"result": "login_issue", "detail": "apply Chrome not running: start it with auto/apply_chrome.sh"}
        page = find_tab(browser, url)
        page.bring_to_front()
        state = to_sign_in(page)
        if check:
            found = {k: visible(page, v) for k, v in A.items()}
            return {"result": "check", "detail": state, "url": page.url, "captcha": visible(page, CAPTCHA),
                    "found": [k for k, v in found.items() if v], "has_account": info["has_account"]}
        if state == "flow":
            return {"result": "signed_in", "detail": "already signed in"}
        if state == "sso":
            return {"result": "sso_required", "detail": page.url}
        if state != "form":
            return {"result": "login_issue", "detail": "no Workday sign-in form found"}
        if visible(page, CAPTCHA):
            return finish(url, "captcha", "CAPTCHA on the sign-in page")
        since = datetime.now(timezone.utc)
        created = False
        if info["has_account"]:
            out = fill_sign_in(page, user, pw)
        elif info["create_accounts"]:
            out = fill_create(page, user, pw)
            created = out in ("flow", "verify", "unknown")
            if out == "in_use":  # an account exists already: sign in with the same password
                out = fill_sign_in(page, user, pw)
        else:
            return {"result": "login_issue", "detail": "no account, and create_accounts is off"}
        if out == "verify":
            out = verify(page, user, pw, company, since)
        if out == "unknown" and created:  # some sites go back to the sign-in form after creating the account
            out = fill_sign_in(page, user, pw) if visible(page, A["password"]) else out
        if out == "flow":
            return finish(url, "created" if created else "signed_in", "")
        if out == "captcha":
            return finish(url, "captcha", "CAPTCHA after submitting")
        return finish(url, "login_issue", out)


def finish(url, result, detail):
    wl.mark(url, {"created": "created", "signed_in": "signed_in"}.get(result, "failed"), detail if result != "created" else "")
    return {"result": result, "detail": detail}


def test_mail():
    user, app_pw = sign_in_email(), env_value("GMAIL_APP_PASSWORD")
    if not app_pw:
        return {"ok": False, "detail": "GMAIL_APP_PASSWORD is not set in config/env.txt"}
    try:
        box = imaplib.IMAP4_SSL(IMAP_HOST)
        box.login(user, app_pw)
        box.logout()
        return {"ok": True, "detail": f"signed in to {user} over IMAP"}
    except imaplib.IMAP4.error as e:
        return {"ok": False, "detail": f"IMAP sign-in failed for {user}: {e}"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("url", nargs="?")
    ap.add_argument("--check", action="store_true", help="go to the sign-in page and report; type nothing")
    ap.add_argument("--test-mail", action="store_true", help="check the Gmail app password")
    a = ap.parse_args()
    if a.test_mail:
        out = test_mail()
    elif not a.url:
        ap.error("give a Workday job link")
    else:
        try:
            out = run(a.url, a.check)
        except RuntimeError as e:
            out = {"result": "login_issue", "detail": str(e)}
        except Exception as e:  # a page that doesn't behave like Workday's usual one: report it, don't crash
            out = {"result": "login_issue", "detail": f"{type(e).__name__}: {str(e).splitlines()[0][:150]}"}
            try:
                wl.mark(a.url, "failed", out["detail"])
            except ValueError:
                pass
    print(json.dumps(out))


def use_venv():
    """Run under the kit's venv, which has Playwright (setup.sh); system python doesn't."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        import os
        if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_PY.parent.parent.resolve():
            os.execv(str(VENV_PY), [str(VENV_PY), __file__, *sys.argv[1:]])
        sys.exit("Playwright is missing: run setup.sh (it installs it in ~/.applypilot-venv).")


if __name__ == "__main__":
    use_venv()
    main()
