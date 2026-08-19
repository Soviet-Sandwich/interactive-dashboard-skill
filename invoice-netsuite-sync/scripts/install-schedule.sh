#!/usr/bin/env bash
# Install the daily 8am run using whatever scheduler this machine has:
# launchd on macOS, a systemd user timer on Linux, cron as a fallback.
#
#   ./scripts/install-schedule.sh            # daily at 08:00 local time
#   ./scripts/install-schedule.sh 07:30      # or at a time you pick
#   ./scripts/install-schedule.sh --uninstall
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNNER="$ROOT/scripts/run-daily.sh"
LABEL="com.invoicesync.daily"

UNINSTALL=0
TIME="08:00"
for arg in "$@"; do
  case "$arg" in
    --uninstall) UNINSTALL=1 ;;
    [0-9][0-9]:[0-9][0-9]) TIME="$arg" ;;
    *) echo "Unrecognised argument: $arg" >&2; exit 2 ;;
  esac
done
HOUR="${TIME%%:*}"
MINUTE="${TIME##*:}"
chmod +x "$RUNNER"

install_launchd() {
  local plist="$HOME/Library/LaunchAgents/$LABEL.plist"
  if (( UNINSTALL )); then
    launchctl unload "$plist" 2>/dev/null || true
    rm -f "$plist"
    echo "Removed the launchd job."
    return
  fi
  mkdir -p "$(dirname "$plist")" "$ROOT/state/logs"
  cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$LABEL</string>
    <key>ProgramArguments</key>
    <array><string>/bin/bash</string><string>$RUNNER</string></array>
    <key>StartCalendarInterval</key>
    <dict><key>Hour</key><integer>$((10#$HOUR))</integer><key>Minute</key><integer>$((10#$MINUTE))</integer></dict>
    <!-- If the Mac was asleep at the scheduled time, run once on wake. -->
    <key>RunAtLoad</key><false/>
    <key>StandardOutPath</key><string>$ROOT/state/logs/launchd.out.log</string>
    <key>StandardErrorPath</key><string>$ROOT/state/logs/launchd.err.log</string>
    <key>WorkingDirectory</key><string>$ROOT</string>
</dict>
</plist>
PLIST
  launchctl unload "$plist" 2>/dev/null || true
  launchctl load "$plist"
  echo "Installed: launchd will run the sync daily at $TIME local time."
  echo "  Check it:  launchctl list | grep $LABEL"
  echo "  Run now:   launchctl start $LABEL"
}

install_systemd() {
  local dir="$HOME/.config/systemd/user"
  if (( UNINSTALL )); then
    systemctl --user disable --now invoice-sync.timer 2>/dev/null || true
    rm -f "$dir/invoice-sync.service" "$dir/invoice-sync.timer"
    systemctl --user daemon-reload 2>/dev/null || true
    echo "Removed the systemd timer."
    return
  fi
  mkdir -p "$dir"
  cat > "$dir/invoice-sync.service" <<UNIT
[Unit]
Description=Post new invoices from the watch folder into NetSuite

[Service]
Type=oneshot
WorkingDirectory=$ROOT
ExecStart=/bin/bash $RUNNER
UNIT
  cat > "$dir/invoice-sync.timer" <<UNIT
[Unit]
Description=Daily invoice sync at $TIME

[Timer]
OnCalendar=*-*-* $HOUR:$MINUTE:00
# If the machine was off at the scheduled time, run at the next opportunity.
Persistent=true

[Install]
WantedBy=timers.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now invoice-sync.timer
  echo "Installed: systemd will run the sync daily at $TIME local time."
  echo "  Check it:  systemctl --user list-timers invoice-sync.timer"
  echo "  Run now:   systemctl --user start invoice-sync.service"
}

install_cron() {
  local entry="$MINUTE $HOUR * * * /bin/bash $RUNNER >> $ROOT/state/logs/cron.log 2>&1"
  local current
  current="$(crontab -l 2>/dev/null | grep -v 'invoice-sync\|run-daily.sh' || true)"
  if (( UNINSTALL )); then
    printf '%s\n' "$current" | crontab -
    echo "Removed the cron entry."
    return
  fi
  printf '%s\n%s\n' "$current" "$entry" | grep -v '^$' | crontab -
  echo "Installed: cron will run the sync daily at $TIME local time."
  echo "  Check it:  crontab -l"
}

if [[ "$(uname -s)" == "Darwin" ]]; then
  install_launchd
elif command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  install_systemd
elif command -v crontab >/dev/null 2>&1; then
  install_cron
else
  echo "No supported scheduler found. Run $RUNNER from whatever scheduler you use." >&2
  exit 1
fi
