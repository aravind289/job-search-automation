---
description: Apply to queued jobs in Chrome, site group by site group (Glassdoor-to-Workday, Workday, Glassdoor, LinkedIn, then the rest).
argument-hint: [number] [workday] [dry-run]
---

Apply to jobs from the queue with the Claude in Chrome browser tools. All paths are inside `ApplyPilot setup/`.

Arguments: $ARGUMENTS
- `workday`: only Workday jobs (site groups `glassdoor_workday` and `workday`).
- a number, e.g. `10`: stop after that many confirmed submissions (skips don't count).
- `dry-run`: fill everything but don't click Submit (see "Dry run" in `auto/apply_task_prompt.md`).

1. Run `python3 "ApplyPilot setup/check_config.py"`. If it reports problems, stop and run `/setup` instead.
2. Workday sign-in runs in the apply Chrome: if `curl -s http://127.0.0.1:9222/json/version` fails, start it with `bash "ApplyPilot setup/auto/apply_chrome.sh"` and, if Claude in Chrome lists more than one browser, use that window. If the Chrome browser tools aren't available, stop and tell them: install the Claude in Chrome extension from https://claude.ai/chrome, sign in with the same Claude account, keep Chrome open, and start Claude Code with `claude --chrome`.
3. If `auto/queue.json` is missing or older than today, run `python3 "ApplyPilot setup/auto/build_queue.py" 15` once. It prints the jobs per site group; the queue is already in the order set by `apply_order` in `config/settings.json` (default: Glassdoor jobs that apply on Workday, Workday, Glassdoor, LinkedIn, other sign-in sites, other).
4. Get five jobs at a time with `python3 "ApplyPilot setup/auto/agent_brief.py"` (with `workday`: add `--groups glassdoor_workday,workday`) and follow `auto/apply_task_prompt.md` for each one: claim, open in a new tab, fill only from the config files, upload the job's `resume`, submit, record with `auto/record.sh`.
5. Sign-in groups (`workday`, `glassdoor_workday`, `other_signin`): run `python3 "ApplyPilot setup/auto/workday_login.py" status` once. If `enabled` and `password_set` are true, sign in to Workday sites (and create the account when there isn't one) with `auto/workday_signin_bot.py`, never by typing the password, following "Workday sign-in" in `auto/apply_task_prompt.md`. Otherwise, and on every non-Workday sign-in site, don't sign in or create anything: record `WAITING - needs you` with `[signup]`, leave the tab open, and move on. If they are already signed in, fill and submit as usual.
6. Keep going until the brief returns no jobs, the daily target is met, the number given is reached, or they stop you. Then run `python3 "ApplyPilot setup/auto/apply_control.py" finish --agent Claude`, close only the tabs you opened that aren't WAITING, and report in at most six lines: submitted, skipped with reasons, Workday accounts created and sign-in problems, waiting for them (with the tabs left open, including dry-run tabs ready to submit), and what's left in each site group.
7. Last, run `python3 "ApplyPilot setup/auto/apply_report.py"` and show its table: time, model calls, tokens and cost for each job, and the resume sent (also saved to `Applications/apply_runs.csv`).
