---
description: Apply to queued jobs in Chrome, site group by site group (Glassdoor-to-Workday, Workday, Glassdoor, LinkedIn, then the rest).
---

Apply to jobs from the queue with the Claude in Chrome browser tools. All paths are inside `ApplyPilot setup/`.

1. Run `python3 "ApplyPilot setup/check_config.py"`. If it reports problems, stop and run `/setup` instead.
2. If the Chrome browser tools aren't available, stop and tell them: install the Claude in Chrome extension from https://claude.ai/chrome, sign in with the same Claude account, keep Chrome open, and start Claude Code with `claude --chrome`.
3. If `auto/queue.json` is missing or older than today, run `python3 "ApplyPilot setup/auto/build_queue.py" 15` once. It prints the jobs per site group; the queue is already in the order set by `apply_order` in `config/settings.json` (default: Glassdoor jobs that apply on Workday, Workday, Glassdoor, LinkedIn, other sign-in sites, other).
4. Get five jobs at a time with `python3 "ApplyPilot setup/auto/agent_brief.py"` and follow `auto/apply_task_prompt.md` for each one: claim, open in a new tab, fill only from the config files, upload the job's `resume`, submit, record with `auto/record.sh`.
5. Sign-in groups (`workday`, `glassdoor_workday`, `other_signin`): if the site shows a sign-in or create-account page, don't sign in or create anything. Record `WAITING - needs you` with `[signup]`, leave the tab open, and move on. If they are already signed in (they can sign in to Workday once in the first tab), fill and submit as usual.
6. Keep going until the brief returns no jobs, the daily target is met, or they stop you. Then run `python3 "ApplyPilot setup/auto/apply_control.py" finish --agent Claude`, close only the tabs you opened that aren't WAITING, and report in at most six lines: submitted, skipped with reasons, waiting for them (with the tabs left open), and what's left in each site group.
