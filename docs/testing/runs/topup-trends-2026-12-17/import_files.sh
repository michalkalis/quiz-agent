#!/usr/bin/env zsh
# Import every approved file of a wave, extra-* included (wave uk3: top-up of the existing uk extra categories).
# Waits for the wave's review. Usage: import_files.sh <wave>
RUN=${0:A:h}; W=$1
until grep -q "WAVE DONE" $RUN/logs/review-$W.log 2>/dev/null; do sleep 30; done
for f in $RUN/approved-${W}_*.json; do
  b=${f:t:r}; grep -q "^Inserted:" $RUN/logs/import-$b.log 2>/dev/null && continue
  $RUN/import.sh ${f:t} --execute > $RUN/logs/import-$b.log 2>&1
done
echo "IMPORT DONE $W $(date '+%H:%M')" >> $RUN/logs/import-waves.log
