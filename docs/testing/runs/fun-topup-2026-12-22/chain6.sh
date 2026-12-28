#!/usr/bin/env zsh
# Waves fun6 (core) and fun7 (extra categories), four languages: generation in parallel streams, then gate, review, rating, merge.
# Per language fun7 is generated while fun6 is reviewed. Resumable. Usage: chain6.sh
RUN=${0:A:h}; cd $RUN; export STOP_AT=${STOP_AT:-80}
count() { python3 -c "import json;print(len(json.load(open('themes-$1.json'))['themes']))"; }
gen() { local l=$1 w=$2 k=$3 n=$(count $2) i; for i in $(seq 0 $((k-1))); do ./run_n.sh $l $w $((n*i/k+1)) $((n*(i+1)/k)) & done; wait; }
for p in "sk 3" "cs 3" "uk 2" "en 2"; do
  a=(${=p}); ( gen $a[1] fun6-$a[1] $a[2]; ( ./review_wave.sh fun6-$a[1] $a[1] ) & ; ( gen $a[1] fun7-$a[1] $a[2]; ./review_wave.sh fun7-$a[1] $a[1] ) & ; wait ) &
done
wait; echo "CHAIN6 DONE $(date '+%H:%M')" >> logs/chain.log
