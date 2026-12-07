---
description: Test Workday sign-in, Gmail verification and form filling on one real Workday job the person picks, as a dry run (never submits).
argument-hint: <workday job url>
---

Run one test application on a real Workday job, end to end, without submitting it. All paths are inside `ApplyPilot setup/`. Job URL: $ARGUMENTS

## 1. The job

1. If no URL was given, ask: "Paste the link to a Workday job you'd like to test with. Pick one you'd genuinely apply to: if the company has no account for you, a real account gets created there." Workday links look like `https://<company>.wd5.myworkdayjobs.com/...` or `https://wd5.myworkdaysite.com/recruiting/<company>/...`.
2. Run `python3 "ApplyPilot setup/auto/workday_login.py" page "<url>"`. If it isn't `workday`, say it isn't a Workday link and ask for another.
3. If the Chrome browser tools aren't available, stop and tell them: install the Claude in Chrome extension from https://claude.ai/chrome, sign in with the same Claude account, keep Chrome open, and start Claude Code with `claude --chrome "/workday-test <url>"`.

## 2. The details a Workday application needs

Run `python3 "ApplyPilot setup/check_config.py" --workday --json`. If `ready` is true, show a 4-line summary (name, email, resume, work authorization) and ask whether to use it. Otherwise ask only for what's missing, one group per message, numbered, following `.claude/commands/setup.md` (groups 1, 2, 5, 6, 7, 8, 9 and 10; skip roles, locations and searches). Never invent a value. In particular:

- **Resume.** Their PDF or Word file (path or drag-and-drop). Copy it to `resumes/resume.pdf`, write the plain-text copy `resumes/resume.txt`, and set `resumes.default` in `config/settings.json`.
- **Email.** The Gmail address they'll apply with. It must be the Gmail account signed in to the Chrome you're driving: Workday sends the verification code there. Save it as `personal.email` in `profile.json`, `email` in `candidate_facts.json` and `gmail_address` in `settings.json`.
- **Application answers** (`answers` in `candidate_facts.json`): the required ones that `check_config.py` lists, and the EEO answers (default "Decline to self-identify").

Write the files from their `*.example.*` templates (`config/profile.json`, `config/candidate_facts.json`, `config/settings.json`), with `"workday_signin": {"enabled": true, "create_accounts": true, "email_codes_from_gmail": true}` in `settings.json`. Read the answers back and set `answers_confirmed` to true only after they confirm.

Password: ask them to open `config/env.txt` (copy `config/env.example.txt` if it's missing; `open -e "ApplyPilot setup/config/env.txt"`) and add `WORKDAY_PASSWORD=<a password they use nowhere else>` themselves. Never ask for it in the chat. Wait until they say it's saved.

Run `check_config.py --workday` again until it prints "Ready for a Workday test".

## 3. Before starting

Tell them in three short lines, and get a yes:
- This is a dry run: Claude fills everything up to the Review page and does not click Submit.
- If they have no account at this company, `auto/workday_signin_bot.py` creates a real Workday account with the sign-in email and `WORKDAY_PASSWORD`, and reads only the verification email over IMAP (`GMAIL_APP_PASSWORD` in `env.txt`). Claude never types the password.
- They can watch in Chrome; CAPTCHAs, and Google / Microsoft / Okta sign-ins, are left to them.

## 4. Run the test

Follow `auto/apply_task_prompt.md` for this one job, in dry-run mode. Its setup check is `check_config.py --workday` here (already passed), and there is no queue or brief: claim it (`apply_control.py claim --agent Claude --url <url> --company <company> --title <title>`; if the claim is refused because the job is in the history, tell them and ask for another job), open it in a new tab, then "Workday sign-in" (including email verification from Gmail) and the form pages, and stop on the Review page. Upload `resumes.default`. Record the result with `record.sh` as `WAITING - needs you` and notes starting `[dry-run] [test]`.

While it runs, keep a checklist of each stage and what happened.

## 5. Report

Give a table, one row per stage, with ✅ worked, ⚠️ needed a fix or a guess, ❌ failed (and why), or ➖ not needed:

| Stage | Result |
|---|---|
| Job page and Apply | |
| Sign-in page type (`workday` / `sso`) | |
| Signed in, or account created | |
| Verification email found by the sign-in script | |
| Code or link used | |
| Resume uploaded and read by Workday | |
| My Information | |
| My Experience (fields Workday parsed wrong, and corrections) | |
| Application Questions | |
| Voluntary Disclosures / Self Identify | |
| Review page reached, all fields match the config | |

Then list:
- Every question the config didn't answer, with a suggested `answers` entry for them to confirm.
- Anything you weren't sure of.
- Next step: "Check the open tab and click Submit yourself if it's right, or close it." After they submit, log it: `RESUME_FILE="ApplyPilot setup/resumes/resume.pdf" "ApplyPilot setup/auto/record.sh" "<url>" submitted "<company>" "<title>" "dry-run test, submitted by hand"`.

Never print the password, and never copy email contents into the report.
