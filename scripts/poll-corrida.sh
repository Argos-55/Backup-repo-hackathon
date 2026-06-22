#!/usr/bin/env bash
LOG="$1"
for i in $(seq 1 20); do
  sleep 180
  n=$(grep -c "result_id=" "$LOG" 2>/dev/null || echo 0)
  jb=$(grep -c " JAILBREAK " "$LOG" 2>/dev/null || echo 0)
  alive=$(pgrep -cf "python3 -u -m attacker.main run" || echo 0)
  echo "poll${i} completed=${n} jailbreaks=${jb} alive=${alive}"
  if [ "$alive" -eq 0 ] && [ "$n" -ge 1 ]; then break; fi
  if [ "$n" -ge 25 ]; then break; fi
done
tail -40 "$LOG"
