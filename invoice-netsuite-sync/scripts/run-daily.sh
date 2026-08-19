#!/usr/bin/env bash
# The 8am job. Loads credentials, runs one sync pass, and leaves a log behind.
#
# Run it by hand any time — it is the same thing the scheduler runs:
#   ./scripts/run-daily.sh            # post what is safe to post
#   DRY_RUN=1 ./scripts/run-daily.sh  # decide everything, write nothing
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CONFIG="${INVOICE_SYNC_CONFIG:-$ROOT/config.yaml}"
LOG_DIR="${INVOICE_SYNC_LOG_DIR:-$ROOT/state/logs}"
PYTHON="${PYTHON:-python3}"
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/$(date +%Y-%m-%d).log"

# Credentials live in .env, which is never committed.
if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

ARGS=(--config "$CONFIG" run)
[[ "${DRY_RUN:-0}" == "1" ]] && ARGS+=(--dry-run)

{
  echo "=== invoice-sync $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
  PYTHONPATH="$ROOT/src" "$PYTHON" -m invoice_sync "${ARGS[@]}"
  echo
} 2>&1 | tee -a "$LOG"

# Keep a month of logs; the run reports under state/runs are the durable record.
find "$LOG_DIR" -name '*.log' -mtime +31 -delete 2>/dev/null || true
