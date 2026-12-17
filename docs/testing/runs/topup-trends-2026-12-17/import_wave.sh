#!/usr/bin/env zsh
# Import every core-category file of a wave (extra-* files of candidate categories are skipped: founder decides first).
# Usage: import_wave.sh <wave>     logs/import-<wave>_<cat>.log; skips files already imported (log has "Inserted:")
RUN=${0:A:h}; W=$1
for f in $RUN/approved-${W}_*.json; do
  b=${f:t:r}; case $b in *_extra-winter-sports|*_extra-football|*_extra-myths|*_extra-pokemon) continue;; esac
  grep -q "^Inserted:" $RUN/logs/import-$b.log 2>/dev/null && continue
  $RUN/import.sh ${f:t} --execute > $RUN/logs/import-$b.log 2>&1
done
echo "IMPORT DONE $W $(date '+%H:%M')" >> $RUN/logs/import-waves.log
