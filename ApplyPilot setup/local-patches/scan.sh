#!/bin/bash
# Scheduled job search, run by launchd at the scan_times in config/settings.json (auto/install_schedule.py).
# 2026-12-06: added. Order: your watchlist companies' career sites, then the job boards (ApplyPilot discover),
# then the Glassdoor bridge and the free pre-filter. ~/.applypilot/pipeline.sh scores, tailors and queues what it finds.
# Logs: ~/.applypilot/logs/scan-YYYYMMDD-HHMM.log, also appended to pipeline-YYYYMMDD.log. Report: Applications/runs/.
A="$HOME/.applypilot"
source "$HOME/.applypilot-venv/bin/activate"
cd "$A" || exit 1
REPO=$(cat "$A/repo_path" 2>/dev/null)
mkdir -p "$A/logs"
# 2026-12-07: each scan also has its own log, read by auto/scan_report.py at the end (report + notification)
L="$A/logs/scan-$(date +%Y%m%d-%H%M).log"
START=$(date -u +%Y-%m-%dT%H:%M:%S+00:00)
EXITS=()
log() { echo "== $(date '+%Y-%m-%d %H:%M:%S') $*" >> "$L"; }

log "scheduled scan: watchlist"
if [ -n "$REPO" ]; then python3 "$REPO/auto/watchlist.py" >> "$L" 2>&1; EXITS+=(--exit "watchlist=$?"); fi
if pgrep -f "applypilot run discover" >/dev/null; then
  log "scheduled scan: job-board search already running, not starting another"
else
  log "scheduled scan: job boards"
  nice -n 10 applypilot run discover >> "$L" 2>&1
  rc=$?; EXITS+=(--exit "job boards=$rc")
  log "scheduled scan: job boards finished (exit $rc)"
fi
if [ -n "$REPO" ]; then
  python3 "$REPO/auto/glassdoor_bridge.py" --daily >> "$L" 2>&1; EXITS+=(--exit "glassdoor bridge=$?")
  python3 "$REPO/auto/prefilter.py" >> "$L" 2>&1; EXITS+=(--exit "pre-filter=$?")
fi
log "scheduled scan done"
[ -n "$REPO" ] && python3 "$REPO/auto/scan_report.py" --log "$L" --start "$START" "${EXITS[@]}" >> "$L" 2>&1
cat "$L" >> "$A/logs/pipeline-$(date +%Y%m%d).log"
