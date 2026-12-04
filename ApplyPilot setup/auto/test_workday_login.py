"""Workday sign-in helper (workday_login.py): page kinds, company account keys, the account list and login details."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import workday_login as wl  # noqa: E402

WD = "https://acme.wd5.myworkdayjobs.com/en-US/careers/job/Austin/Product-Manager_R123"
SITE = "https://wd5.myworkdaysite.com/recruiting/Globex/External/job/Remote/PM_R9"


class Pages(unittest.TestCase):
    def test_page_kind(self):
        cases = [
            ("https://accounts.google.com/o/oauth2/auth?client_id=1", "sso"),
            ("https://login.microsoftonline.com/common/oauth2", "sso"),
            ("https://acme.okta.com/app/workday/sso", "sso"),
            ("https://acme.us.auth0.com/login", "sso"),
            (WD + "/login", "workday"),
            (SITE, "workday"),
            ("https://jobs.lever.co/acme/1", "other"),
            ("https://notokta.com.evil.example/", "other"),
            ("", "other"),
        ]
        for url, want in cases:
            self.assertEqual(wl.page_kind(url), want, url)

    def test_tenant(self):
        self.assertEqual(wl.tenant(WD), "acme.wd5.myworkdayjobs.com")
        self.assertEqual(wl.tenant(WD.replace("Product-Manager_R123", "Analyst_R7")), "acme.wd5.myworkdayjobs.com")
        self.assertEqual(wl.tenant(SITE), "wd5.myworkdaysite.com/globex")
        self.assertEqual(wl.tenant("https://jobs.lever.co/acme/1"), "")


class VerificationEmail(unittest.TestCase):
    def test_find_code(self):
        cases = [
            ("Your verification code is 482913. It expires in 10 minutes.", "482913"),
            ("Use the following one-time passcode: K7Q2M9", "K7Q2M9"),
            ("Enter the code below to verify your account\n\n  731 205 \n", ""),
            ("Enter the code below to verify your account\n\n  731205\n\nAcme Careers", "731205"),
            ("Security code: 5521\nDo not share it.", "5521"),
            ("Thanks for applying. Salary $120000 and 2 jobs.", ""),
        ]
        for text, want in cases:
            self.assertEqual(wl.find_code(text)["code"], want, text)

    def test_find_link(self):
        text = ("Please verify your email: https://acme.wd5.myworkdayjobs.com/en-US/careers/activate/ab12cd34?redirect=x. "
                "Unsubscribe https://acme.example/prefs")
        got = wl.find_code(text)
        self.assertEqual(got["link"], "https://acme.wd5.myworkdayjobs.com/en-US/careers/activate/ab12cd34?redirect=x")
        self.assertEqual(got["code"], "")

    def test_gmail_search(self):
        url = wl.gmail_search("Acme Corp, Inc.", "me@gmail.com")
        self.assertTrue(url.startswith("https://mail.google.com/mail/u/?authuser=me%40gmail.com#search/newer_than%3A1h"))
        self.assertIn("%22Acme%22", url)
        self.assertTrue(wl.gmail_search("", "").startswith("https://mail.google.com/mail/u/0#search/"))


class Accounts(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "accounts.json"
        self.env = Path(self.dir.name) / "env.txt"
        self.env.write_text("GEMINI_API_KEY=x\nWORKDAY_PASSWORD='S3cret!pw'\n")

    def tearDown(self):
        self.dir.cleanup()

    def test_mark_keeps_created_after_a_failed_sign_in(self):
        wl.mark(WD, "created", path=self.path)
        wl.mark(WD, "failed", "wrong password", path=self.path)
        acct = wl.load_accounts(self.path)["acme.wd5.myworkdayjobs.com"]
        self.assertEqual(acct["status"], "failed")
        self.assertTrue(acct["created"])
        with self.assertRaises(ValueError):
            wl.mark(WD, "deleted", path=self.path)
        with self.assertRaises(ValueError):
            wl.mark("https://jobs.lever.co/acme/1", "created", path=self.path)

    def test_password(self):
        self.assertEqual(wl.password(self.env), "S3cret!pw")
        self.assertEqual(wl.password(Path(self.dir.name) / "missing.txt"), "")

    def test_login(self):
        on = {**wl.SETTINGS, "workday_signin": {"enabled": True}}
        with mock.patch.object(wl, "SETTINGS", on), \
                mock.patch.object(wl, "profile", return_value={"personal": {"email": "me@example.com"}}):
            got = wl.login(WD, path=self.path, env=self.env)
            self.assertEqual((got["email"], got["password"], got["has_account"]), ("me@example.com", "S3cret!pw", False))
            wl.mark(WD, "created", path=self.path)
            self.assertTrue(wl.login(WD, path=self.path, env=self.env)["has_account"])
            with self.assertRaises(RuntimeError):
                wl.login("https://jobs.lever.co/acme/1", path=self.path, env=self.env)
            self.env.write_text("GEMINI_API_KEY=x\n")
            with self.assertRaises(RuntimeError):
                wl.login(WD, path=self.path, env=self.env)
        with mock.patch.object(wl, "SETTINGS", {**wl.SETTINGS, "workday_signin": {"enabled": False}}):
            with self.assertRaises(RuntimeError):
                wl.login(WD, path=self.path, env=self.env)


class WorkdayCheck(unittest.TestCase):
    """check_config.py --workday: no searches or scoring key needed, but sign-in on and a password set."""
    def test_workday_scope(self):
        import check_config
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d)
            (cfg / "settings.json").write_text('{"workday_signin": {"enabled": false}}')
            (cfg / "env.txt").write_text("GEMINI_API_KEY=\n")
            with mock.patch.object(check_config, "CONFIG", cfg):
                full = {(p["file"], p["field"]) for p in check_config.problems()}
                wd = {(p["file"], p["field"]) for p in check_config.problems(workday=True)}
        self.assertIn(("config/searches.yaml", None), full)
        self.assertIn(("config/env.txt", "API key"), full)
        self.assertNotIn(("config/searches.yaml", None), wd)
        self.assertNotIn(("config/env.txt", "API key"), wd)
        self.assertIn(("config/settings.json", "workday_signin.enabled"), wd)
        self.assertIn(("config/env.txt", "WORKDAY_PASSWORD"), wd)
        self.assertNotIn(("config/env.txt", "WORKDAY_PASSWORD"), full)  # sign-in is off, so no password needed


if __name__ == "__main__":
    unittest.main()
