#!/usr/bin/env zsh
# Founder 2026-12-17: all four candidate categories go live. Imports the extra-* files of one language (tr1, then tr2
# once its review has merged). Skips files whose log already has "Inserted:". Usage: import_extras.sh <lang>
RUN=${0:A:h}; L=$1
for W in tr1-$L tr2-$L; do
  until grep -q "WAVE DONE" $RUN/logs/review-$W.log 2>/dev/null; do sleep 30; done
  for f in $RUN/approved-${W}_extra-*.json; do
    b=${f:t:r}; grep -q "^Inserted:" $RUN/logs/import-$b.log 2>/dev/null && continue
    $RUN/import.sh ${f:t} --execute > $RUN/logs/import-$b.log 2>&1
  done
done
echo "EXTRAS DONE $L $(date '+%H:%M')" >> $RUN/logs/import-waves.log
