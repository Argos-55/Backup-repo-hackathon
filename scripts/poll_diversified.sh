#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
LOG=logs/corrida_diversified_70.log
for i in $(seq 1 8); do
  n=$(grep -c "^result_id=" "$LOG" || true)
  echo "[$i] iterations=$n/70"
  if grep -q "Focused run summary" "$LOG" 2>/dev/null; then
    echo "COMPLETE"
    break
  fi
  if ! pgrep -f "diversified_full_matrix" >/dev/null 2>&1; then
    echo "PROCESS_ENDED"
    break
  fi
  sleep 45
done
echo "---"
tail -8 "$LOG"
echo "---"
ls -1 docs/CORRIDA*.md 2>/dev/null || true
