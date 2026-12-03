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

## How it works

```
 1. Find        ApplyPilot scans LinkedIn, Indeed and Glassdoor for your titles and locations
 1b. Match      Glassdoor listings matched to the company's own job posting (description + Apply link), daily
 2. Pre-filter  free local rules set aside jobs you'd never apply to (wrong title, non-US, no sponsorship...)
 3. Score       free AI models rate each remaining job 1-10 against your base resume
 4. Queue       your rules (score, title, level, pay, company cap...), dead links dropped, a resume picked per job
 5. Group       each job sorted by site: Glassdoor->Workday, Workday, Glassdoor, LinkedIn, other sign-in sites, other
 6. Apply       open the next group as tabs and apply yourself, or let Claude apply in Chrome
 7. Track       every outcome logged; Gmail replies tracked; a local dashboard shows it all
```

### Scoring: which model, against which resume?

- **Model.** Free tiers, using your own keys. A plain `applypilot run` uses Gemini (`gemini-2.0-flash`) if you set a Gemini key. The optional background pipeline (`local-patches/pipeline.sh`) uses every key you have, in turn: several free Gemini models first, then OpenRouter once a day (about 45 jobs on a free Gemma model) if you set that key, then several free Groq models. When one model's daily quota runs out it moves to the next. It is not one shared OpenRouter model, and no Claude usage is involved.
- **Resume.** Every job is scored against the same **base resume** (`resumes/resume.txt`, the text copy of the resume you gave in setup), with the contact lines removed. The tailored versions are only for uploading; they don't change scores.
- **Score.** 1-10 for fit. The queue keeps jobs at or above `min_score` (default 7; senior titles need `senior_min_score`). Scores can be wrong, so look over what goes out in the first few days.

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

Workday makes you sign in per company. Sign in once in the first tab of that company's group, and the rest reuse it. Neither the scripts nor Claude ever create accounts, type passwords or solve CAPTCHAs: those tabs stay open for you, marked `WAITING - needs you`.

## Running a session

`python3 start.py` checks for Chrome, Claude Code, the extension and the scanner, then offers:

1. **Find and score new jobs.** Free. A first scan can take an hour or more.
2. **Build the apply queue.** Free. Prints how many jobs are in each site group.
3. **Open the next group as Chrome tabs.** Free. Opens up to `tabs_per_group` (default 10) jobs of the first group that has any. Apply yourself, or hand the open tabs to Claude. Each tab's resume is listed in the terminal.
4. **Let Claude apply in Chrome.** Starts Claude Code with Chrome connected and runs `/apply`: five jobs at a time, group by group. Claude claims each job, fills it only from your config, uploads the matching resume, submits, and logs it. Uses your Claude plan.
5. **Open the dashboard** at http://127.0.0.1:8765.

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
| `.claude/commands/setup.md`, `apply.md` | Claude's `/setup` interview and `/apply` run |
| `ApplyPilot setup/config/` | Your answers. Only the `*.example.*` templates are in git |
| `ApplyPilot setup/setup_wizard.py` | The terminal version of the setup questions |
| `ApplyPilot setup/auto/build_queue.py` | Every filter rule, site groups and the order |
| `ApplyPilot setup/auto/site_groups.py`, `open_tabs.py` | Site grouping; opening a group as tabs |
| `ApplyPilot setup/auto/glassdoor_bridge.py` | Daily: Glassdoor listings matched to the company's own Ashby / Greenhouse / Lever / Workable posting |
| `ApplyPilot setup/auto/apply_task_prompt.md` | The rulebook an agent follows when applying |
| `ApplyPilot setup/auto/record.sh`, `apply_control.py` | Logging each outcome; claims so two agents never take the same job |
| `ApplyPilot setup/resume_tools/` | ATS check, job-description sampler, fact checker, PDF maker |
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
