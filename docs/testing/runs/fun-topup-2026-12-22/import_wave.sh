#!/usr/bin/env zsh
# Import every approved file of a wave, two files at a time. Skips files whose log already has "Inserted:". Usage: import_wave.sh <wave>
RUN=${0:A:h}; W=$1
for f in $RUN/approved-${W}_*.json; do
  b=${f:t:r}; grep -q "^Inserted:" $RUN/logs/import-$b.log 2>/dev/null && continue
  while [ $(jobs -r | wc -l) -ge 2 ]; do sleep 5; done
  $RUN/import.sh ${f:t} --execute > $RUN/logs/import-$b.log 2>&1 &
done
wait; echo "IMPORT DONE $W $(date '+%H:%M')" >> $RUN/logs/import-waves.log
