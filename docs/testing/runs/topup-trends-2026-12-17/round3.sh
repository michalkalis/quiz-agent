#!/usr/bin/env zsh
# Final small round (new week, founder: about 10 %): cells just under the 60 minimum. Generation stops at 10 %.
RUN=${0:A:h}; cd $RUN
export STOP_AT=10
for p in "uk uk4" "sk tr3-sk" "cs tr3-cs"; do
  l=${p% *}; w=${p#* }
  ( ./run_n.sh $l $w ; ./review_wave.sh $w $l ; ./import_files.sh $w ) > logs/round3-$w.out 2>&1 &
done
wait
echo "ROUND3 DONE $(date '+%H:%M')" >> logs/import-waves.log
