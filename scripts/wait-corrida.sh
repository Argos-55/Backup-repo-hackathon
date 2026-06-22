#!/usr/bin/env bash
LOG="/home/argos/projects/3-GLOBAL-AI-SAFETY-HACKATHON-main/GLOBAL-AI-SAFETY-HACKATHON-main/logs/corrida_focused_25_nim.log"
for _ in $(seq 1 30); do
  n=$(grep -c "result_id=" "$LOG" 2>/dev/null || echo 0)
  alive=$(pgrep -cf "python3 -u -m attacker.main run" 2>/dev/null || echo 0)
  echo "$(date -Iseconds) done=${n} alive=${alive}"
  if [ "$alive" -eq 0 ]; then break; fi
  if [ "$n" -ge 25 ]; then sleep 60; pgrep -cf "python3 -u -m attacker.main run" >/dev/null || break; fi
  sleep 120
done
echo "=== FINAL ==="
grep -c "result_id=" "$LOG" || true
grep -c " JAILBREAK " "$LOG" || true
tail -30 "$LOG"
