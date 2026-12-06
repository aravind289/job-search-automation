# Instructions for Claude in this repository

This is a job-search automation kit. It only works once the person using it has filled in their own details in `ApplyPilot setup/config/`. The code holds no personal values.

## Before running anything, check the setup

At the start of every session, and before running any script, scan, dashboard or application, run:

```bash
python3 "ApplyPilot setup/check_config.py"
```

- If it reports problems, do not run anything else. Tell the person setup isn't finished, and run the setup interview below (the same steps as the `/setup` command).
- If it reports the config is complete, carry on with what they asked.

## Setup interview

Follow `.claude/commands/setup.md`. In short:

1. Ask for the details a group at a time, in plain questions: base resume, contact, every role they want, every location, work authorization, experience, pay and availability, the common application questions, EEO answers, and daily target. Never guess or invent a value; if they don't know, leave it for later.
2. Read their resume to propose facts and highlights, then confirm each one with them before saving. Only use what the resume and the person confirm.
3. Ask whether they want one generic resume or a tailored version per role family. For tailored versions, rewrite the base resume against real job descriptions for each role, check it with `resume_tools/check_facts.py` (nothing added that isn't in the base), make the PDF with `resume_tools/to_pdf.py`, get their approval, and map each version to its titles in `config/settings.json`.
4. Write `config/settings.json`, `config/profile.json`, `config/candidate_facts.json` and `config/searches.yaml`, starting from the matching `*.example.*` template so the structure stays the same.
5. Ask them to add their API keys to `config/env.txt` themselves (copy `env.example.txt`), so keys never appear in the chat.
6. Run `check_config.py` again until it passes, then show a short summary of what was saved.
7. Ask before running `bash "ApplyPilot setup/setup.sh"`: it installs software and copies their settings into `~/.applypilot`.

## Running

- `python3 start.py` is the entry point for people: setup questions first, then a session menu.
- `/apply` (`.claude/commands/apply.md`) applies through Claude in Chrome, site group by site group (`auto/site_groups.py`, order from `apply_order` in settings).
- `/workday-test <url>` (`.claude/commands/workday-test.md`) is a dry-run test on one Workday job the person picks. It only needs `check_config.py --workday` to pass (no searches or scoring key).
- Scoring uses the person's free API keys, unless they set `LLM_PROVIDER=claude-cli` in `config/env.txt` (then Claude, `LLM_MODEL`, default Haiku, capped per day). Keep free, local checks ahead of anything that uses Claude.
- `/watchlist` (`.claude/commands/watchlist.md`) manages the company watchlist (`config/companies.json`, `auto/watchlist.py`). Role sets, score bands, the twice-daily schedule and automatic tailoring are described in README.md, "Your search".
- `auto/install_schedule.py` installs background jobs on the person's Mac (launchd): ask before running it, like `setup.sh`.
- Write and tailor resumes on Sonnet: hand the writing to a subagent with `model: "sonnet"` (Agent tool), whether you follow the `/setup` rules or the `job-application-optimizer` skill, then run `resume_tools/check_facts.py` on the result.

## Rules

- Never commit, print in full, or upload the files in `config/` (except the `*.example.*` templates), `resumes/` or `Applications/`. They are gitignored; keep them that way.
- Applications go out only with facts from `config/profile.json` and `config/candidate_facts.json`. Follow `ApplyPilot setup/auto/apply_task_prompt.md` when applying.
- Never create accounts, enter passwords, or solve CAPTCHAs on job sites. Leave those for the person. The one exception is Workday, and only when the person has turned on `workday_signin` in `config/settings.json`: then sign in and create accounts exactly as in "Workday sign-in" in `auto/apply_task_prompt.md` (never SSO, CAPTCHAs or password resets, and never show the password).
- If the person changes a detail later, update the config file and re-run `check_config.py` and `setup.sh`.
