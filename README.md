# Job search automation

Find jobs on LinkedIn, Indeed and Glassdoor, score each one against your resume with free AI models, filter them by your own rules, and work through them in Chrome, either yourself (it opens the tabs) or with Claude doing the applying through Claude in Chrome. It runs on your Mac, and your details stay there.

Built around [ApplyPilot](https://pypi.org/project/applypilot/) (the job scanner). The code holds no personal details: everything about you lives in `ApplyPilot setup/config/`, which git ignores.

## Quick start

```bash
git clone https://github.com/aravindramesh2806/job-search-automation.git
cd job-search-automation
python3 start.py
```

The first time, `start.py` asks the questions it needs before anything runs. After that it asks: **"Now that we have all the details, do you want us to run a session?"**

New to the terminal? [INSTRUCTIONS.md](INSTRUCTIONS.md) walks through every step.

## What you need

| | Why | Where |
|---|---|---|
| A Mac with Python 3 | Everything runs locally; the background scanner uses macOS `launchd` | Built in (`python3 --version`) |
| Google Chrome | Applications happen in your own browser | [google.com/chrome](https://www.google.com/chrome/) |
| Claude Code | Best way to do setup (it reads and reviews your resume), and needed for Claude to apply | [claude.com/claude-code](https://claude.com/claude-code) |
| Claude in Chrome extension | Lets Claude fill in forms in your Chrome. Sign in with the same Claude account | [claude.ai/chrome](https://claude.ai/chrome) |
| One free AI key | Scores jobs. Gemini or Groq (both free); OpenRouter optional | [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com/keys), [OpenRouter](https://openrouter.ai/keys) |
| Your resume (PDF or Word) | Every job is scored against it, and it's what gets uploaded | |

You can skip Claude Code and the extension if you only want the tabs opened for you and apply yourself.

## First run: the questions

`start.py` offers two ways to answer: **with Claude** (recommended: it runs `/setup` in Claude Code) or **right in the terminal**. Both ask the same things, a group at a time, and both show your saved answers as defaults when you run them again.

1. **Your resume.** Upload or drag it in. It becomes your *base resume*: every job is scored against it and every answer must agree with it. It gets an **ATS check** (score out of 100, with fixes): readable text, contact details at the top, standard section names, results with numbers, length, dates, your target titles and common job-post terms. With Claude, it also reads the PDF for layout problems an ATS trips on (tables, columns, icons, text in headers) and can make the fixes for you to approve.
2. **Contact details** for forms.
3. **Jobs you want.** Every title (for example Product Manager, Product Owner, Business Analyst), levels to skip, title words to avoid, companies to avoid.
4. **Locations,** most preferred first; US-only or not; your time zone.
5. **Work authorization and sponsorship.**
6. **Experience and education.**
7. **Pay and availability:** salary and range, the lowest pay to apply for, full-time or contract, notice, start date, relocation, remote/hybrid/on-site, travel.
8. **Gender and voluntary EEO answers** (race, veteran, disability). "Decline to self-identify" is always an option.
9. **The questions most forms ask:** 18 or older, worked here before, referred, non-compete, government employee, security clearance, background check, drug test, driver's license, how you heard about the job, texts, pronouns.
10. **Facts the agents may quote:** highlights copied from your resume (numbers exactly as written), skills, and anything they must never claim.
11. **Daily target.**

It reads everything back and asks you to confirm. Nothing is guessed. Then it asks you to paste your AI key into `ApplyPilot setup/config/env.txt` yourself (never into a chat).

### One resume or one per role?

If your titles span different kinds of roles (say Product Manager and Business Analyst), Claude recommends a tailored version for each: same employers, titles, dates and numbers, but a headline, summary and bullet order aimed at that role, matched to terms from real job posts. `resume_tools/check_facts.py` confirms nothing was added that isn't in your base resume, and you approve each one. Each version is mapped to a title pattern in `config/settings.json` (`resumes.variants`), so a "Product Owner" job automatically gets the Product Owner resume. If all your titles are one kind of role, one well-fixed resume is the better choice.

### Resume skill (optional): job-application-optimizer

`.claude/skills/job-application-optimizer/` is a third-party Claude skill (from [onewave-ai/claude-skills](https://github.com/onewave-ai/claude-skills), MIT; same files as `npx skills add https://github.com/onewave-ai/claude-skills --skill job-application-optimizer`). In Claude Code it's used when you ask to "optimize my resume for this job posting", write a cover letter, or prepare for an interview. It's plain instructions and templates with no scripts. Its template suggests adding achievements "if true", so always run `resume_tools/check_facts.py` on what it writes.

To see whether it does better than the kit's own tailoring rules on your resume, compare them on a real job post:

```bash
pbpaste > /tmp/job.txt     # copy the job description first
python3 "ApplyPilot setup/resume_tools/compare_tailoring.py" --jd /tmp/job.txt --model sonnet --runs 3
```

Each run is a fresh `claude -p` in an empty folder, alternating the two methods. You get a table of input, cached and output tokens, the cost Claude Code reports (the API-equivalent price; on a subscription it's plan usage, not a bill), time, the ATS score against that job post, the share of the post's keywords in the resume, and numbers or names the tailored resume added that aren't in your base resume. Every tailored resume and the report are saved in `resumes/comparisons/<time>/` (gitignored). It uses your Claude plan: on Sonnet, expect a few cents of API-equivalent usage per run.

## How it works

```
 0. Schedule   twice a day (scan_times, default 07:00 and 16:00): your watchlist companies first, then the boards
 1. Find        ApplyPilot scans LinkedIn, Indeed and Glassdoor for your titles and locations (role sets, round robin)
 1a. Watchlist  the career sites of companies you picked (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday)
 1b. Match      Glassdoor listings matched to the company's own job posting (description + Apply link), daily
 2. Pre-filter  free local rules set aside jobs you'd never apply to (wrong title, non-US, no sponsorship...)
 3. Score       free AI models rate each remaining job 1-10 against your base resume
 3b. Tailor     jobs scoring 6 get a resume tailored to them (Claude Sonnet, fact-checked); 7+ use your resume as is
 4. Queue       your rules (score, title, level, pay, company cap...), dead links dropped, a resume picked per job;
                watchlist jobs first, role sets mixed 3:2:1
 5. Group       each job sorted by site: Glassdoor->Workday, Workday, Glassdoor, LinkedIn, other sign-in sites, other
 6. Apply       open the next group as tabs and apply yourself, or let Claude apply in Chrome
 7. Track       every outcome logged; Gmail replies tracked; a local dashboard shows it all
```

### Scoring: which model, against which resume?

- **Model.** Free tiers, using your own keys, unless you choose Claude (below). A plain `applypilot run` uses Gemini (`gemini-2.0-flash`) if you set a Gemini key. The optional background pipeline (`local-patches/pipeline.sh`) uses every key you have, in turn: several free Gemini models first, then OpenRouter once a day (about 45 jobs on a free Gemma model) if you set that key, then several free Groq models. When one model's daily quota runs out it moves to the next. It is not one shared OpenRouter model, and no Claude usage is involved.
- **Scoring with Claude Haiku instead (optional).** In `config/env.txt` set `LLM_PROVIDER=claude-cli` and `LLM_MODEL=haiku`, then run `setup.sh`. It installs ApplyPilot 0.3.0 with `local-patches/llm.py` and `config.py`, which add a Claude option (each job is one `claude -p --model haiku` call with no tools). No Gemini or Groq key is needed. It uses your Claude plan, the same one `/apply` uses, so the background pipeline caps it at `CLAUDE_SCORE_PER_CYCLE` (default 40) jobs a cycle and `CLAUDE_SCORE_DAILY` (default 300) a day. A plain `applypilot run` has no cap, so limit it yourself (`APPLYPILOT_SCORE_LIMIT=50 applypilot run score`).
- **Resume.** Every job is scored against the same **base resume** (`resumes/resume.txt`, the text copy of the resume you gave in setup), with the contact lines removed. The tailored versions are only for uploading; they don't change scores.
- **Score.** 1-10 for fit. The queue keeps jobs at or above `min_score` (default 7; senior titles need `senior_min_score`), plus jobs in `tailor_score_band` once they have a tailored resume ([score bands](#score-bands-tailor-or-apply-as-is)). Scores can be wrong, so look over what goes out in the first few days.

### Site groups and the order they're worked in

`auto/build_queue.py` puts every job in one group, based on where it was found and where its Apply button goes:

| Order | Group | What it means |
|---|---|---|
| 1 | `glassdoor_workday` | Found on Glassdoor, applies on Workday (sign-in needed) |
| 2 | `workday` | Applies on Workday, found anywhere else (sign-in needed) |
| 3 | `glassdoor` | Found on Glassdoor, applies on the company's own form |
| 4 | `linkedin` | Found on LinkedIn (Easy Apply or the company's form) |
| 5 | `other_signin` | Other sites that need an account (iCIMS, Taleo, SuccessFactors...) |
| 6 | `other` | Everything else (Indeed, Greenhouse, Lever, Ashby...) |

**Glassdoor jobs.** Glassdoor gives the scanner only a title and a company (no description, no Apply link), so a Glassdoor listing can't be scored on its own. Once a day the pipeline runs `auto/glassdoor_bridge.py`: it takes recent Glassdoor listings whose titles pass your `scan_title_keep` / `scan_title_drop` / `title_exclude` rules, looks each one up on the company's own public Ashby, Greenhouse, Lever or Workable board, and when exactly one opening there has the same title (and a fitting location) adds that posting, with its full description and Apply link, as a new job. It is then pre-filtered, scored and queued like any other job, in the `glassdoor` group. Public APIs only, no AI, and it only adds rows. Run it by hand with `python3 "ApplyPilot setup/auto/glassdoor_bridge.py" --dry-run` to see what it would add. Companies that hire only through Workday or their own career site aren't matched yet, so `glassdoor_workday` stays mostly empty.

The queue is worked one group at a time in that order, best jobs first inside each group. Change the order with `apply_order` in `config/settings.json`. Set `include_account_sites` to `false` to leave sign-in sites out entirely.

Workday makes you sign in per company. Sign in once in the first tab of that company's group, and the rest reuse it. By default neither the scripts nor Claude ever create accounts, type passwords or solve CAPTCHAs: those tabs stay open for you, marked `WAITING - needs you`.

See [Applying on Workday](#applying-on-workday) to let Claude sign in, create the accounts and read the verification emails for you.

## Your search: role sets, watchlist, schedule, tailoring

All optional, all in `config/settings.json` (and `config/companies.json` for the watchlist).

### Role sets (three priorities)

`role_sets` holds up to three groups of job titles, priority 1 first. Each has `queries` (what to search for), a `title_pattern` (which job titles belong to it) and, optionally, its own `resume`.

| Stage | How the priority is used |
|---|---|
| Searching | Every scan searches **all** sets, taking one query from each in turn (P1, P2, P3, P1, ...). If a board starts refusing requests part way through, every set has still had its turn. |
| Scoring | The daily scoring limit goes to watchlist jobs first, then P1, then P2, then P3. |
| Applying | Inside each site group the queue mixes the sets by `role_set_weights` (default `[3, 2, 1]`: three P1 jobs, two P2, one P3, again). P1 leads, but P2 and P3 jobs still go out while they're new. |

After changing the sets, run `python3 "ApplyPilot setup/auto/role_sets.py" --write-searches` (rewrites the `queries:` list in `searches.yaml`) and `setup.sh`. With role sets, leave `scan_title_keep` empty: every set's `title_pattern` is used.

### Company watchlist

List the companies you want watched in `config/companies.json` (copy `companies.example.json`): a name and the careers page URL. `auto/watchlist.py` reads each company's public job board, with no browser and no AI:

- Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Workday (`*.myworkdayjobs.com`, `myworkdaysite.com`) are read directly.
- For a careers page on the company's own site, it looks for one of those boards linked from the page, then tries the company name as a board name. What it finds is remembered in `auto/watchlist_boards.json`.
- A company with none of those is listed under "check by hand" in the digest.

Openings whose title fits a role set (and passes your excluded titles and US-only rule) are added as jobs under site `watchlist`. They are scored first and go first in their site group. Each opening is reported once, in `Applications/watchlist/<date>.md`, with a Mac notification when anything is new.

In Claude Code: `/watchlist add <url> [name]`, `/watchlist list`, `/watchlist check` (a dry run). By hand: `python3 "ApplyPilot setup/auto/watchlist.py" --dry-run`.

### Twice-a-day schedule

`python3 "ApplyPilot setup/auto/install_schedule.py"` (after `setup.sh`) installs two background jobs on your Mac:

- **The scan**, at each of `scan_times` (default `07:00` and `16:00`, your Mac's clock): the watchlist, then the job boards, then the Glassdoor bridge and the free pre-filter. A scan missed while the Mac slept runs when it wakes.
- **The pipeline**, all the time: scoring, tailoring and queueing what the scans found. It no longer searches on its own.

`--print` shows what it would install, and `--uninstall` removes both. Applying is never scheduled: it runs only when you start `/apply`. Logs are in `~/.applypilot/logs/`.

### Score bands: tailor or apply as is

| Score | What happens |
|---|---|
| `min_score` and up (default 7) | Applied to with your resume as it is (or the role set's resume) |
| `tailor_score_band` (default `[6, 6]`) | `auto/tailor_queue.py` writes a resume tailored to the job, then it's queued with that PDF |
| Below | Not applied to |

Tailoring uses Claude Sonnet with the kit's tailoring rules, about 5 cents of plan usage a job, at most `tailor_daily` (default 30) a day. Each version is checked before it's used:

1. **Facts.** Any number that isn't in your base resume, or a tool or skill from the job post that your resume doesn't have, gets one retry asking Claude to take it out. If it's still there, the job is rejected.
2. **ATS.** The tailored version must score at least as well as your base resume on `ats_check.py` against that job post.

Kept versions wait in `<tailored_dir>/ready/` (setting `tailored_dir`, default `resumes/tailored`) and are listed in `auto/tailored.json`. Once an application with one is submitted, `record.sh` moves it up to `<tailored_dir>/`, named `<base resume>_<company>_<title>_<date>.pdf`, so you can see which resume went to which company. A rejected job isn't tried again or applied to. `python3 "ApplyPilot setup/auto/tailor_queue.py" --status` lists them, and `--dry-run` tailors one job and shows the checks without saving anything. Set `tailor_score_band` to `[0, 0]` to turn tailoring off.

### Reports: each scan and each application run

- **After every scheduled scan**, `auto/scan_report.py` writes `Applications/runs/<date>_<time>.md` and shows a Mac notification. Problems come first, each with a plain explanation: a step that failed, job boards that blocked the search, company Workday sites that refused it, and a scan that found nothing new. Then it lists new jobs by source and each step's summary.
- **After `/apply`** (for example `/apply 10` to stop after 10 submissions), `auto/apply_report.py` reads the Claude Code session and lists, for each job: company, title, outcome, the resume sent, time taken, model calls, tokens and cost at API prices. The rows go to `Applications/apply_runs.csv`, which opens in Excel or Numbers. You can run it again at any time, for example `--since 2026-12-01`.

### How many a day

`daily_target` caps confirmed applications per day. Each application in Chrome takes about 3 to 6 minutes, so a high target (200) means many hours of browser time and, usually, two `/apply` sessions side by side. Scoring has to keep up too: allow roughly 4 scored jobs per application (`CLAUDE_SCORE_DAILY` in `config/env.txt`). The dashboard shows the real rate, so adjust after the first week.

## Running a session

`python3 start.py` checks for Chrome, Claude Code, the extension and the scanner, then offers:

1. **Find and score new jobs.** Free. A first scan can take an hour or more.
2. **Build the apply queue.** Free. Prints how many jobs are in each site group.
3. **Open the next group as Chrome tabs.** Free. Opens up to `tabs_per_group` (default 10) jobs of the first group that has any. Apply yourself, or hand the open tabs to Claude. Each tab's resume is listed in the terminal.
4. **Let Claude apply in Chrome.** Starts Claude Code with Chrome connected and runs `/apply`: five jobs at a time, group by group. Claude claims each job, fills it only from your config, uploads the matching resume, submits, and logs it. Uses your Claude plan.
5. **Open the dashboard** at http://127.0.0.1:8765.
6. **Workday dry run.** Claude signs in to and fills the queued Workday jobs, but stops on each Review page without submitting (`/apply workday dry-run`). See [Applying on Workday](#applying-on-workday).

The same steps by hand:

```bash
source ~/.applypilot-venv/bin/activate && applypilot run --validation lenient   # find and score
python3 "ApplyPilot setup/auto/build_queue.py" 15                               # queue, grouped
python3 "ApplyPilot setup/auto/open_tabs.py"                                    # next group as tabs
python3 "ApplyPilot setup/auto/open_tabs.py" --group workday --limit 5          # a chosen group
python3 "ApplyPilot setup/auto/open_tabs.py" --all-groups --list                # preview, open nothing
python3 "ApplyPilot setup/resume_tools/ats_check.py" "ApplyPilot setup/resumes/resume.txt" --roles "Product Manager"
python3 "ApplyPilot setup/dashboard.py"                                         # dashboard
```

In Claude Code: `/setup` to change answers or resumes, `/apply` to apply.

## Dashboard

A local page that shows your whole job search in one place. It runs on your Mac, only reads your data, and refreshes itself every few seconds.

**Launch it** (either way):

```bash
python3 start.py          # then choose 5. Open the dashboard
```

```bash
python3 "ApplyPilot setup/dashboard.py"
```

Then open **http://127.0.0.1:8765** in Chrome. Leave the terminal window open while you use it; press `Ctrl+C` there to stop it. If port 8765 is taken, add `--port 8766` and open that port instead.

**What's on it:**

| Tab | What it shows |
|---|---|
| Today | What's happening right now, and an **Apply now** button (tick Claude and/or Codex) that queues a request for an agent |
| Applications | Applications sent today, plus application statuses and recruiter emails read from your Gmail |
| Daily | Day by day: jobs found, scored, scored 8+, applied. Click a day to filter the Jobs tab to it |
| Jobs | Every job found, with filters (status, score, remote/on-site, company, role type, pay) and top companies |
| Drafts | Resumes and cover letters ApplyPilot drafted. Not fact-checked: read every line against your real resume before using one |
| Insights | Fit scores, pay ranges and how much of the scan has been scored |
| Live workflow | Each job moving live from found to scored to rules check to applied, plus today's application outcomes |
| Health | Scoring health, pipeline activity and the latest scores |

The menu and **Run / Stop** buttons at the top start or stop an ApplyPilot run: find new jobs, score them, or both (the drafting options make the unchecked drafts above). **Apply now** only adds a request to the queue: the dashboard never applies or fills forms itself, and it never starts Claude. An agent session (`/apply`) picks the request up.

## Applying on Workday

Workday is the site most big employers use for applications, and the hardest one to automate:

- **An account per company.** Each company's Workday site (for example `acme.wd5.myworkdayjobs.com`) has its own accounts, so you need one account for every company you apply to.
- **Email verification.** Many companies email you a code or a link when you create the account, and you can't continue until you've entered it.
- **Long forms.** Five or six pages (My Information, My Experience, Application Questions, Voluntary Disclosures, Self Identify, Review) and many screening questions.
- **Resume parsing.** Workday reads your resume to pre-fill your work history, and often gets employers, dates or schools wrong.

> **How sign-in is typed (2026-12-07).** Claude in Chrome won't type passwords or verification codes into websites, even when you allow it. So the typing is done by `auto/workday_signin_bot.py`, a Playwright script on your Mac. It attaches to the agent's tab in the **apply Chrome**, a separate Chrome profile started with `bash "ApplyPilot setup/auto/apply_chrome.sh"` that has the Claude extension installed. The script signs in or creates the account, and reads the verification email over IMAP with a Gmail app password (`GMAIL_APP_PASSWORD` in `env.txt`, read-only). The agent never sees the password. Check the email setup with `workday_signin_bot.py --test-mail`, and the page detection without typing anything with `workday_signin_bot.py "<job link>" --check`.

There are two ways to handle it:

| | You sign in (default) | Claude signs in (optional) |
|---|---|---|
| Sign-in page | Claude stops, records `WAITING - needs you [signup]` and leaves the tab open | Claude signs in, or creates the account |
| Email verification | You | Claude reads the code from your Gmail in Chrome |
| Filling and submitting | Claude, once you're signed in to that company | Claude |
| Your password | Never seen by Claude | Read by Claude from `config/env.txt` to type it |

### 1. One-time setup (Claude signs in)

1. **Finish the main setup** (`python3 start.py`) so `check_config.py` passes.
2. **Pick a job-site password** you don't use anywhere else. Every company's Workday account gets this same password, and Claude reads it to type it in, so it must not be the password for your email, bank or anything else. Write it down somewhere safe.
3. **Add it to `ApplyPilot setup/config/env.txt`** yourself, on its own line (never in a chat):
   ```
   WORKDAY_PASSWORD=your-job-site-password
   ```
4. **Turn it on** in `ApplyPilot setup/config/settings.json`:
   ```json
   "workday_signin": {"enabled": true, "create_accounts": true, "email_codes_from_gmail": true}
   ```
   | Option | What it does |
   |---|---|
   | `enabled` | Master switch. `false` = Claude never signs in anywhere |
   | `create_accounts` | Create an account when the company has none for your email. `false` = sign in only; new companies become `WAITING` |
   | `email_codes_from_gmail` | Read verification emails in Gmail. `false` = a verification step becomes `WAITING` |
5. **Gmail.** Workday sends verification emails to the email in `config/profile.json` (`personal.email`). In the Chrome that Claude uses, sign in to that Gmail account. If it isn't a Gmail address, set `email_codes_from_gmail` to `false`.
6. **Chrome.** Install the Claude in Chrome extension (https://claude.ai/chrome), sign in with your Claude account, and keep Chrome open.
7. **Check it:**
   ```bash
   python3 "ApplyPilot setup/check_config.py"                 # must pass; it flags a missing WORKDAY_PASSWORD
   python3 "ApplyPilot setup/auto/workday_login.py" status    # "enabled": true, "password_set": true (never prints it)
   ```

### 2. Run it

Build the queue first (`python3 start.py`, option 2, or `python3 "ApplyPilot setup/auto/build_queue.py" 15`). It prints how many jobs are in `glassdoor_workday` and `workday`.

| What | How |
|---|---|
| **Test on one job you pick**: no scan or queue needed, filled but not submitted | `claude --chrome "/workday-test <workday job url>"` (see below) |
| **Dry run**: Workday jobs from the queue, filled but not submitted | `python3 start.py`, option 6, or `claude --chrome "/apply workday dry-run"` |
| Workday jobs only, submitted | `claude --chrome "/apply workday"` |
| Every site group, Workday first | `python3 start.py`, option 4, or `claude --chrome /apply` |

#### Test on one Workday job first

`/workday-test` runs the whole Workday flow on one real job you choose, without a scan, an AI key or a queue:

1. Pick a Workday job you'd genuinely apply to (a link like `https://<company>.wd5.myworkdayjobs.com/...`). If you have no account at that company, a real one gets created.
2. Sign in to Gmail in Chrome with the email you'll apply with, and keep the Claude in Chrome extension on.
3. Run `claude --chrome "/workday-test <the job link>"`.
4. Claude asks only for what a Workday application needs: your resume, contact details and Gmail, work authorization, experience, and the usual answers. It then asks you to add `WORKDAY_PASSWORD` to `config/env.txt` yourself. `python3 "ApplyPilot setup/check_config.py" --workday` checks it's all there.
5. It signs in or creates the account, reads the verification code from Gmail, uploads your resume, fills each page, and stops on the Review page without submitting.
6. It reports every stage as worked, needed a fix, or failed: sign-in, the Gmail code, each form page, and the fields Workday parsed wrong. It also lists questions your config didn't answer, with suggested answers. Check the tab and submit it yourself if it's right.

Then do the queue dry run on two or three jobs. Each one stays open on Workday's Review page: read every field, fix anything wrong, and click Submit yourself. When the dry runs look right, run it without `dry-run`.

### 3. What happens on each Workday job

1. **Pick and claim.** `agent_brief.py` gives five jobs at a time (`--groups glassdoor_workday,workday` with `workday`), and `apply_control.py claim` makes sure no other agent takes the same job.
2. **Open and check.** Claude opens the apply link in a new tab and skips jobs whose posting rules you out (closed, no sponsorship, clearance, pay under your minimum, outside the US).
3. **Apply.** It clicks Apply, then "Apply Manually" (it uses "Autofill with Resume" only when that's the only choice).
4. **The sign-in page.** `workday_login.py page <url>` says what kind it is:
   | Page | What Claude does |
   |---|---|
   | Google, Microsoft, Okta or Auth0 (`sso`), or only "Sign in with Google / Microsoft / LinkedIn" buttons | Never signs in. Records `WAITING - needs you [sso_required]` |
   | The company's own Workday sign-in (`workday`) | Continues to step 5 |
   | Anything else | Treats it as a blocker: `WAITING - needs you` |
5. **Sign in or create the account.** `workday_login.py login <apply url>` gives the email (from `profile.json`), the password (from `env.txt`) and whether an account was already made for this company. Claude:
   - **Tries to sign in first.** If that works, the company is marked `signed_in`.
   - **No account, and `create_accounts` is on:** clicks Create Account, enters the email and the password twice, ticks only the box needed to create an account (privacy or account terms), and submits. The company is marked `created`.
   - **Never** uses "Forgot password", resets a password, or types the password anywhere but this company's Workday page.
6. **Email verification**, if asked. See [section 4](#4-email-verification-from-gmail).
7. **Fill the form,** page by page, clicking Save and Continue:
   | Workday page | Filled from |
   |---|---|
   | Resume upload | The job's resume from the queue (`resumes` in `settings.json`), uploaded first; Claude waits for Workday to read it |
   | My Information | `profile.json` → `personal` (name, address, phone, email); "How did you hear" from `answers.how_heard`; "Previously worked here" from `answers.previously_employed_here` |
   | My Experience | Checked against your resume and `candidate_facts.json`: wrong employers, titles, dates and schools are corrected, invented entries deleted. Skills from `skills`, websites from `linkedin_url` |
   | Application Questions | `candidate_facts.json` → `answers` (work authorization, sponsorship, salary, notice, relocation, clearance, 18+, non-compete...). A question they don't cover becomes `WAITING - needs you` with the question; Claude never guesses |
   | Voluntary Disclosures / Self Identify | `profile.json` → `eeo_voluntary` (gender, race, veteran, disability) |
8. **Review and submit.** On the Review page Claude checks every field against `profile.json` and `candidate_facts.json`, then clicks Submit and waits for the confirmation. In a dry run it stops here instead.
9. **Record.** `record.sh` logs the outcome in `Applications/applications_log.csv`. On a submission it also marks the job applied and saves a copy of the resume used.
10. **Next job.** Claude stays signed in to that company in the browser, so its other jobs skip steps 4-6. Claude then moves to the next job.

### 4. Email verification from Gmail

When a Workday site shows a code box, or says "check your email to verify your account":

1. Claude leaves the Workday tab as it is: no reloading, and no Resend yet.
2. `workday_login.py gmail "<company>"` gives a Gmail search link for the account in `profile.json`, covering the last hour of Workday emails or emails naming the company. Claude opens it in a new tab.
3. Claude opens only the newest matching email, the one that arrived after it created the account or asked for the code.
4. `workday_login.py code` pulls out the code (like `482913` or `K7Q2M9`) or the verify/activate link from the email's text. If it finds neither, Claude reads the email itself.
5. **Code:** typed into Workday's code box. **Link:** opened in the Gmail tab, which verifies the account; then Claude signs in again in the Workday tab if asked.
6. The Gmail tab is closed.
7. **No email yet:** Claude refreshes every 30 seconds for about 2 minutes and checks Spam once. It then presses Resend once and waits again. Still nothing: `WAITING - needs you [login_issue] no verification email`.

Codes expire after about 10 minutes, and a resent code replaces the old one, so Claude always uses the newest email. It never opens, replies to, sends, deletes, archives or labels any other email, and never copies email contents into the logs.

You can check the extractor yourself:

```bash
echo "Your verification code is 482913" | python3 "ApplyPilot setup/auto/workday_login.py" code
# {"code": "482913", "link": ""}
```

### 5. Outcomes and what to do

| Logged as | Meaning | What you do |
|---|---|---|
| `submitted` | Applied and confirmed | Nothing |
| `WAITING - needs you [dry-run] ready to submit` | Dry run: filled, stopped on Review | Check the open tab, fix anything, click Submit |
| `WAITING - needs you [sso_required]` | The company only offers Google / Microsoft / Okta sign-in | Sign in yourself in the open tab and finish |
| `WAITING - needs you [login_issue] <reason>` | Sign-in, account creation or verification failed | See [Troubleshooting](#7-troubleshooting) and finish in the open tab |
| `WAITING - needs you [signup]` | Automatic sign-in is off, or another site that needs an account | Sign in or create the account, then finish |
| `WAITING - needs you <question>` | A question your config doesn't answer | Answer it in the tab. Add the answer to `candidate_facts.json` → `answers` so next time it's automatic |
| `skipped <reason>` | The posting rules you out or is closed | Nothing |

`WAITING` tabs stay open for 24 hours. A `WAITING` job isn't picked up again automatically, because the claim and the history block it to prevent duplicate applications. Finish it yourself in its tab; once you've submitted it, log it:

```bash
RESUME_FILE="ApplyPilot setup/resumes/<file you uploaded>.pdf" "ApplyPilot setup/auto/record.sh" "<apply url>" submitted "<company>" "<title>" "finished by hand"
```

### 6. Commands and files

| Command | What it does |
|---|---|
| `workday_login.py status` | Is it on, is a password set, how many company accounts are known |
| `workday_login.py page <url>` | `sso`, `workday` or `other` |
| `workday_login.py login <apply url>` | Email, password and account status for that company (Claude uses this; it prints the password) |
| `workday_login.py mark <apply url> created\|signed_in\|failed [note]` | Records what happened at that company |
| `workday_login.py gmail "<company>"` | Gmail search link for the verification email |
| `workday_login.py code` | Reads an email's text and prints the code and/or link |

`ApplyPilot setup/auto/workday_accounts.json` (gitignored) lists every company site where an account was created or used, with the date and last result. Delete a company's entry to make Claude treat it as new.

### 7. Troubleshooting

- **"An account with this email already exists" but sign-in fails.** You made that account earlier with another password. In the open tab, use "Forgot password" yourself and set it to your `WORKDAY_PASSWORD`; future jobs at that company will then sign in automatically.
- **No verification email arrives.** Check that `personal.email` in `profile.json` is the Gmail you're signed in to in Chrome, and look in Spam. Some companies' emails take several minutes: finish those yourself.
- **The code is rejected.** It was probably an older code. Press Resend in the tab and use the newest email.
- **A CAPTCHA appears.** Claude never solves them. Solve it in the open tab and finish.
- **Claude in Chrome won't type the password.** The extension can decline to enter passwords or create accounts. Those jobs end up as `[login_issue]`; sign in yourself and finish. After you've signed in to a company, Claude can fill its other jobs.
- **Wrong work history on My Experience.** Workday's resume parsing is unreliable. Claude corrects it, but check it in the dry runs. A resume with plain section headings and no tables or columns parses best (see the ATS check in setup).
- **A screening question keeps stopping it.** Add the answer to `answers` in `candidate_facts.json` (only if it's true for every job), then re-run `check_config.py`.
- **Turn it off.** Set `"enabled": false` under `workday_signin`, or remove `WORKDAY_PASSWORD` from `env.txt`.

### Before you turn it on

- The password passes through Claude's session when it's typed. That's why it must be one you use nowhere else.
- Claude reads one email per verification in your Gmail tab, and nothing else.
- Some companies' terms don't allow automated sign-ups or applications. You're responsible for what's submitted and for following each site's terms.

## Token usage

Most of the work is free, and only two things use your Claude plan.

| Step | Uses | Cost to your Claude plan |
|---|---|---|
| Finding jobs, pre-filtering, queue, dead-link checks, site groups, opening tabs, ATS check, dashboard | Local code | None |
| Scoring | Your free Gemini / Groq / OpenRouter keys | None (each has its own free daily limit) |
| `/setup` with Claude | Claude reading your resume, reviewing it, and writing tailored versions | Once, during setup |
| `/apply` with Claude in Chrome | Claude reading each application page and filling it in | Every application |

How to keep applying cheap:

- **Free work runs first.** Every rule that code can check (title, pay, location, sponsorship wording, dead postings, duplicates, already applied) is applied before Claude opens a page, so Claude only sees jobs worth applying to.
- **Small batches.** `/apply` gets five jobs at a time from `auto/agent_brief.py`, never the whole queue.
- **It stops itself.** `apply_task_prompt.md` checks plan usage before each job and stops at 70% of the 5-hour limit or 85% of the weekly limit (85% of the 5-hour limit mid-run).
- **Short sessions.** A long Claude session re-reads its history on every step. Start a fresh session for each apply run.
- **Smaller model.** Form filling works well on Sonnet; you don't need the largest model for it.
- **Do the sign-in sites yourself.** Workday and similar sites take the most steps. Opening them as tabs (option 3) and finishing them yourself costs nothing.

See your usage in Claude under Settings > Usage.

## Files

| Path | What it is |
|---|---|
| `start.py` | Start here: setup questions, then the session menu |
| `.claude/commands/setup.md`, `apply.md` | Claude's `/setup` interview and `/apply` run (`/apply workday dry-run` for Workday only, without submitting) |
| `.claude/commands/workday-test.md` | `/workday-test <url>`: a dry-run test on one Workday job you pick ([guide](#test-on-one-workday-job-first)) |
| `ApplyPilot setup/config/` | Your answers. Only the `*.example.*` templates are in git |
| `ApplyPilot setup/setup_wizard.py` | The terminal version of the setup questions |
| `ApplyPilot setup/auto/build_queue.py` | Every filter rule, site groups and the order |
| `ApplyPilot setup/auto/site_groups.py`, `open_tabs.py` | Site grouping; opening a group as tabs |
| `ApplyPilot setup/auto/role_sets.py` | Role sets: search order, the 3:2:1 apply mix, writing `searches.yaml` ([guide](#role-sets-three-priorities)) |
| `ApplyPilot setup/auto/watchlist.py`, `.claude/commands/watchlist.md` | Company watchlist and `/watchlist` ([guide](#company-watchlist)) |
| `ApplyPilot setup/auto/tailor_queue.py` | Tailored resumes for jobs in `tailor_score_band` ([guide](#score-bands-tailor-or-apply-as-is)) |
| `ApplyPilot setup/auto/install_schedule.py` | Installs the twice-a-day scan and the pipeline on your Mac ([guide](#twice-a-day-schedule)) |
| `ApplyPilot setup/auto/glassdoor_bridge.py` | Daily: Glassdoor listings matched to the company's own Ashby / Greenhouse / Lever / Workable posting |
| `ApplyPilot setup/auto/apply_task_prompt.md` | The rulebook an agent follows when applying |
| `ApplyPilot setup/auto/workday_login.py` | Optional Workday sign-in: sign-in page type, login, accounts per company, Gmail verification codes ([guide](#applying-on-workday)) |
| `ApplyPilot setup/auto/record.sh`, `apply_control.py` | Logging each outcome; claims so two agents never take the same job |
| `ApplyPilot setup/resume_tools/` | ATS check, job-description sampler, fact checker, PDF maker, tailoring comparison (`compare_tailoring.py`) |
| `.claude/skills/job-application-optimizer/` | Optional third-party resume / cover letter / interview skill ([details](#resume-skill-optional-job-application-optimizer)) |
| `ApplyPilot setup/tracker/` | Reads application emails for statuses and recruiter leads |
| `ApplyPilot setup/dashboard.py` | Local dashboard (http://127.0.0.1:8765) |
| `ApplyPilot setup/local-patches/` | Optional: continuous scanning and model rotation (see its README) |

## Privacy

- Your answers (`config/`, except the templates), resumes (`resumes/`) and application history (`Applications/`) are gitignored and never leave your Mac, except to the job sites you apply to.
- Job descriptions and your resume text (without the contact lines) go to the AI scoring service you chose.
- Keys live in `config/env.txt`. Don't paste them into a chat or commit them.

## Tests

```bash
python3 -m unittest discover -s "ApplyPilot setup/auto" -p "test_*.py"
python3 -m unittest discover -s "ApplyPilot setup/tracker"
```

## Good to know

- AI scores can be wrong. Check what goes out, especially early on.
- You're responsible for what gets submitted. Keep every answer true, and follow each site's terms.
- Stuck? See the troubleshooting table in [INSTRUCTIONS.md](INSTRUCTIONS.md).
