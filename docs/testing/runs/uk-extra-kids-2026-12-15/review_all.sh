#!/usr/bin/env zsh
# v2 (scope change 22:30): start review.py for each cell (main or round) once all its gen files exist; max 2 at once.
# Specs: cat:lang:round:expected-files. Log logs/review.log. Resumable (skips cells with reviews/<cell>.json).
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
export PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
SPECS=()
SPECS=(extra-christmas:uk::13 extra-video-games:uk::13 extra-superheroes:uk::6 extra-harry-potter:uk::8 extra-dune:uk::13 extra-hunger-games:uk::13 extra-techno:uk::13)
while true; do
  left=0; running=$(ls $RUN/logs | grep -c '\.reviewing$')
  for s in $SPECS; do
    cat=${s%%:*}; rest=${s#*:}; lang=${rest%%:*}; rest=${rest#*:}; R=${rest%%:*}; T=${rest#*:}
    c=$cat-$lang; [ -n "$R" ] && c=$c-t$R
    [ -s $RUN/reviews/$c.json ] && continue
    [ -e $RUN/logs/$c.failed ] && continue
    left=$((left+1)); [ -e $RUN/logs/$c.reviewing ] && continue
    if [ -n "$R" ]; then pat="^$cat-$lang-t$R-[0-9]+\.json\$"; else pat="^$cat-$lang-[0-9]+\.json\$"; fi
    have=$(ls $RUN/gen | grep -cE "$pat")
    [ $have -lt $T ] && continue
    # a round is reviewed after its main cell, so pass 1 sees the main cell's kept rows
    [ -n "$R" ] && [ $cat != extra-techno ] && [ ! -s $RUN/reviews/$cat-$lang.json ] && continue
    [ $running -ge 2 ] && continue
    touch $RUN/logs/$c.reviewing; running=$((running+1))
    echo "start $c $(date '+%H:%M')" >> $RUN/logs/review.log
    ( $MAIN/.venv/bin/python $RUN/review.py $cat $lang $R >> $RUN/logs/review.log 2>&1; rc=$?; echo "end $c rc=$rc $(date '+%H:%M')" >> $RUN/logs/review.log; [ $rc -ne 0 ] && touch $RUN/logs/$c.failed; rm -f $RUN/logs/$c.reviewing ) &
  done
  [ $left -eq 0 ] && { echo "ALL REVIEWED $(date '+%H:%M')" >> $RUN/logs/review.log; break; }
  sleep 120
done
