#!/usr/bin/env zsh
# New week (after the 12-17 11:00 reset), founder: about 10 % of it. At 8 % generation streams stop (they are
# resumable); at 12 % imports, reviews and fresh jobs are paused (SIGSTOP; resume: pkill -CONT -f <pattern>).
RUN=${0:A:h}; PAT='import_questions_json.py|run_fresh.py|regate_|topup-trends-2026-12-17/(review|rate)\.py'
while [ $(date +%H%M) -lt 1103 ]; do sleep 30; done
while true; do
  U=$( (cd /tmp && timeout 90 claude -p "/usage" < /dev/null 2>/dev/null) | grep -o "Current week (all models): [0-9]*%" | grep -o "[0-9]*" | head -1)
  if [ -n "$U" ] && [ $U -lt 50 ]; then
    echo "new week ${U}% $(date '+%H:%M')" >> $RUN/logs/guard.log
    [ $U -ge 8 ] && pkill -f "run(_n)?\.sh (uk|en|sk|cs) " && echo "generation stopped at ${U}%" >> $RUN/logs/guard.log
    [ $U -ge 12 ] && { pkill -STOP -f "$PAT"; echo "imports paused at ${U}% $(date '+%H:%M')" >> $RUN/logs/guard.log; exit 0; }
  fi
  sleep 180
done
