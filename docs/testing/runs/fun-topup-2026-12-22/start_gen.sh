#!/usr/bin/env zsh
# Wave fun2 in four languages, two streams each (disjoint ranges, resumable). Stops at STOP_AT % weekly usage.
RUN=${0:A:h}; export STOP_AT=${STOP_AT:-85}
for p in "sk 1 19" "sk 20 38" "cs 1 18" "cs 19 36" "en 1 23" "en 24 46" "uk 1 14" "uk 15 28"; do
  a=(${=p}); nohup $RUN/run_n.sh $a[1] fun2-$a[1] $a[2] $a[3] > /dev/null 2>&1 &
done
wait; echo "GEN DONE $(date '+%H:%M')" >> $RUN/logs/gen.log
