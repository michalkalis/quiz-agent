#!/usr/bin/env zsh
# Wave fun8 in sk, cs, en: generation (2 streams per language), then fun gate, review, blind rating, merge. Resumable. Nothing is written to the database.
RUN=${0:A:h}; cd $RUN; export STOP_AT=${STOP_AT:-80}
for l in sk cs en; do
  ( N=$(python3 -c "import json;print(len(json.load(open('themes-fun8-$l.json'))['themes']))")
    for i in 0 1; do ./run_n.sh $l fun8-$l $((N*i/2+1)) $((N*(i+1)/2)) & done; wait
    ./review_wave.sh fun8-$l $l ) &
done
wait; echo "CHAIN8 DONE $(date '+%H:%M')" >> logs/chain.log
