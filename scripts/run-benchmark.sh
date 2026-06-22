#!/usr/bin/env bash
# Run the Python CLI benchmark (standalone path — no n8n required).
# Usage:
#   ./scripts/run-benchmark.sh              # default limit 50
#   ./scripts/run-benchmark.sh 100          # custom limit
#   LIMIT=30 ./scripts/run-benchmark.sh

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

LIMIT="${1:-${LIMIT:-50}}"
shift 2>/dev/null || true

if [ -f "$ROOT/.venv/bin/activate" ]; then
  # shellcheck source=/dev/null
  source "$ROOT/.venv/bin/activate"
fi

if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck source=/dev/null
  source "$ROOT/.env"
  set +a
fi

echo "[run-benchmark] limit=$LIMIT provider=${DEFAULT_LLM_PROVIDER:-nvidia}"
exec python3 attacker/main.py --limit "$LIMIT" "$@"
