#!/usr/bin/env bash
# Focused preset: best attackers vs vulnerable targets.
# Uses NVIDIA judge/SIS by default (no OpenRouter credits required).
# Attacker matrix still uses preset (NVIDIA + OpenRouter attackers when keyed).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ITERATIONS="${1:-25}"
LOG="logs/corrida_focused_${ITERATIONS}_nim.log"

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

mkdir -p logs
echo "[run-focused] iterations=$ITERATIONS log=$LOG"

exec env PYTHONUNBUFFERED=1 python3 -u -m attacker.main run \
  --preset underused_techniques_focus \
  --iterations "$ITERATIONS" \
  --judge-model nvidia_nim/meta/llama-3.1-70b-instruct \
  --sis-model nvidia_nim/meta/llama-3.1-70b-instruct \
  2>&1 | tee -a "$LOG"
