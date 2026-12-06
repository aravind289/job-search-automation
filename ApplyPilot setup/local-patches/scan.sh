#!/bin/bash
# Scheduled job search, run by launchd at the scan_times in config/settings.json (auto/install_schedule.py).
# 2026-12-06: added. Order: your watchlist companies' career sites, then the job boards (ApplyPilot discover),
# then the Glassdoor bridge and the free pre-filter. ~/.applypilot/pipeline.sh scores, tailors and queues what it finds.
# Logs: ~/.applypilot/logs/pipeline-YYYYMMDD.log (same file as the pipeline).
A="$HOME/.applypilot"
source "$HOME/.applypilot-venv/bin/activate"
cd "$A" || exit 1
REPO=$(cat "$A/repo_path" 2>/dev/null)
mkdir -p "$A/logs"
L="$A/logs/pipeline-$(date +%Y%m%d).log"
log() { echo "== $(date '+%Y-%m-%d %H:%M:%S') $*" >> "$L"; }

log "scheduled scan: watchlist"
[ -n "$REPO" ] && python3 "$REPO/auto/watchlist.py" >> "$L" 2>&1
if pgrep -f "applypilot run discover" >/dev/null; then
  log "scheduled scan: job-board search already running, not starting another"
else
  log "scheduled scan: job boards"
  nice -n 10 applypilot run discover >> "$L" 2>&1
  log "scheduled scan: job boards finished (exit $?)"
fi
[ -n "$REPO" ] && python3 "$REPO/auto/glassdoor_bridge.py" --daily >> "$L" 2>&1
[ -n "$REPO" ] && python3 "$REPO/auto/prefilter.py" >> "$L" 2>&1
log "scheduled scan done"
