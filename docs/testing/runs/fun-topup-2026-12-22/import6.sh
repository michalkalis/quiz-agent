#!/usr/bin/env zsh
# Import a wave prefix in the given languages side by side. Usage: import6.sh fun6 sk cs en uk
RUN=${0:A:h}; cd $RUN; W=$1; shift
for l in $@; do ./import_wave.sh $W-$l & done; wait; echo "IMPORT6 DONE $W $* $(date '+%H:%M')" >> logs/import-waves.log
