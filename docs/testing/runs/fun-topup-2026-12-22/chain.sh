#!/usr/bin/env zsh
# After the generation of a wave: fun gate, review, rating, merge. uk then gets the second wave (extra categories).
RUN=${0:A:h}; cd $RUN; export STOP_AT=85
wait_gen() { while pgrep -f "run_n\.sh $1 $2 " > /dev/null; do sleep 15; done }
for l in sk cs en uk; do ( wait_gen $l fun2-$l; ./review_wave.sh fun2-$l $l ) & done
( wait_gen uk fun2-uk; ./run_n.sh uk fun3-uk 1 14 & ./run_n.sh uk fun3-uk 15 28 & wait; ./review_wave.sh fun3-uk uk ) &
wait; echo "CHAIN DONE $(date '+%H:%M')" >> logs/chain.log
