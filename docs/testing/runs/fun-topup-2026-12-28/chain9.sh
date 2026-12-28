#!/usr/bin/env zsh
# Wave fun9 in sk, cs, en: generation (2 streams per language), then fun gate, review, blind rating, merge. Resumable. Nothing is written to the database.
RUN=${0:A:h}; cd $RUN; export STOP_AT=${STOP_AT:-80}
for l in sk cs en; do
  ( N=$(python3 -c "import json;print(len(json.load(open('themes-fun9-$l.json'))['themes']))")
    for i in 0 1; do ./run_n.sh $l fun9-$l $((N*i/2+1)) $((N*(i+1)/2)) & done; wait
    ./review_wave.sh fun9-$l $l ) &
done
wait; echo "CHAIN8 DONE $(date '+%H:%M')" >> logs/chain.log
WT=${RUN:h:h:h:h}; export PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared; PY=/Users/agent/code/quiz-agent/.venv/bin/python
$PY twins.py fun9-en en; $PY twins.py fun9-sk sk & $PY twins.py fun9-cs cs & wait
echo "TWINS9 DONE $(date '+%H:%M')" >> logs/chain.log
