#!/usr/bin/env zsh
# Import questions<round>-<lang>.json for the given languages, two at a time. Usage: import_all.sh <round or -> <lang>...
RUN=${0:A:h}; R=${1#-}; shift
for l in $@; do
  while [ $(jobs -r | wc -l) -ge 2 ]; do sleep 5; done
  $RUN/import.sh questions$R-$l.json --execute > $RUN/logs/import$R-$l.log 2>&1 &
done; wait; echo "IMPORT DONE $R $* $(date '+%H:%M')" >> $RUN/logs/imports.log
