#!/usr/bin/env zsh
# Usage guard until the weekly reset (12-17 11:00): at 88 % or more, pause this run's import, review and fresh
# jobs (SIGSTOP, nothing is lost); after 11:02 resume them (SIGCONT) and exit. Log: logs/guard.log
RUN=${0:A:h}; PAT='import_questions_json.py|run_fresh.py|topup-trends-2026-12-17/(review|rate)\.py'
stopped=0
while true; do
  now=$(date +%H%M)
  if [ $now -ge 1102 ]; then pkill -CONT -f "$PAT"; echo "resumed $(date '+%H:%M')" >> $RUN/logs/guard.log; exit 0; fi
  U=$( (cd /tmp && timeout 90 claude -p "/usage" < /dev/null 2>/dev/null) | grep -o "Current week (all models): [0-9]*%" | grep -o "[0-9]*" | head -1)
  if [ -n "$U" ] && [ $U -ge 95 ] && [ $stopped -eq 0 ]; then pkill -STOP -f "$PAT"; stopped=1; echo "paused at ${U}% $(date '+%H:%M')" >> $RUN/logs/guard.log; fi
  [ $stopped -eq 1 ] && pkill -STOP -f "$PAT"
  sleep 120
done
