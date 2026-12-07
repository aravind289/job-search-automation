"""Workday sign-in script (auto/workday_signin_bot.py): reading verification emails. No browser or network."""
import unittest
from email.message import EmailMessage

import workday_signin_bot as bot


class MailText(unittest.TestCase):
    def test_link_in_html_email(self):
        m = EmailMessage()
        m.set_content("<p>Please <a href=\"https://acme.wd5.myworkdayjobs.com/verify?token=abc123\">Verify Account</a></p>",
                      subtype="html")
        found = bot.wl.find_code(bot.mail_text(m))
        self.assertEqual(found["link"], "https://acme.wd5.myworkdayjobs.com/verify?token=abc123")

    def test_code_in_plain_email(self):
        m = EmailMessage()
        m.set_content("Hello,\nYour verification code is 482913. It expires in 10 minutes.")
        self.assertEqual(bot.wl.find_code(bot.mail_text(m))["code"], "482913")


class Captcha(unittest.TestCase):
    def test_workday_no_captcha_box_is_not_a_captcha(self):
        self.assertNotIn("noCaptcha", bot.CAPTCHA)
        self.assertIn("size=invisible", bot.CAPTCHA)


if __name__ == "__main__":
    unittest.main()
