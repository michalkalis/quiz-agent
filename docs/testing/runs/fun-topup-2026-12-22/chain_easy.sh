#!/usr/bin/env zsh
# Wave fun4 (easy) in four languages, then gate, review, rating, merge per language.
RUN=${0:A:h}; cd $RUN; export STOP_AT=85
for p in "sk 15 30" "cs 15 30" "en 20 40" "uk 10 20"; do
  a=(${=p}); ( ./run_n.sh $a[1] fun4-$a[1] 1 $a[2] & ./run_n.sh $a[1] fun4-$a[1] $((a[2]+1)) $a[3] & wait; ./review_wave.sh fun4-$a[1] $a[1] ) &
done
wait; echo "EASY DONE $(date '+%H:%M')" >> logs/chain.log
