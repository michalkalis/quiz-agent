#!/usr/bin/env zsh
# Review every category of one wave (review.py, at most PARW cells at once), then the blind difficulty rating
# and the merge. Resumable (cells with reviews/<wave>_<cat>.json are skipped). Log: logs/review-<wave>.log
# Usage: review_wave.sh <wave> <lang>
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}; W=$1; L=$2; PARW=${PARW:-2}
export PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared; PY=$MAIN/.venv/bin/python
LOG=$RUN/logs/review-$W.log
$PY $RUN/fun_gate.py $W $L >> $LOG 2>&1 || { echo "GATE FAILED" >> $LOG; exit 1; }
CATS=($($PY -c "import json; print(' '.join(sorted({t['category'] for t in json.load(open('$RUN/themes-$W.json'))['themes']})))"))
for c in $CATS; do
  [ -s $RUN/reviews/${W}_$c.json ] && continue
  while [ $(jobs -r | wc -l) -ge $PARW ]; do sleep 20; done
  echo "start $c $(date '+%H:%M')" >> $LOG
  ( $PY $RUN/review.py $W $L $c >> $LOG 2>&1; echo "end $c rc=$? $(date '+%H:%M')" >> $LOG ) &
done
wait
$PY $RUN/rate.py $W $L >> $LOG 2>&1 && $PY $RUN/merge.py $W >> $LOG 2>&1
echo "WAVE DONE $W $(date '+%H:%M')" >> $LOG
