#!/bin/bash
# Start the apply Chrome: its own profile (~/.applypilot/chrome-apply) with the DevTools port 9222 open, so
# auto/workday_signin_bot.py can sign in to Workday in the tab the agent is using. Chrome only opens that port for a
# profile other than your everyday one, hence the separate profile.
# 2026-12-07: added. First time: install the Claude in Chrome extension in this window and sign in to Claude;
# sign in to LinkedIn / Glassdoor here too if you apply there. Then run /apply with this window open.
PROFILE="$HOME/.applypilot/chrome-apply"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if curl -s --max-time 2 http://127.0.0.1:9222/json/version >/dev/null; then
  echo "apply Chrome is already running (port 9222)"; exit 0
fi
mkdir -p "$PROFILE"
"$CHROME" --user-data-dir="$PROFILE" --remote-debugging-port=9222 --no-first-run --no-default-browser-check "$@" >/dev/null 2>&1 &
for _ in $(seq 20); do
  curl -s --max-time 1 http://127.0.0.1:9222/json/version >/dev/null && { echo "apply Chrome started (profile $PROFILE, port 9222)"; exit 0; }
  sleep 0.5
done
echo "Chrome did not open port 9222; is another Chrome using this profile?" >&2; exit 1
