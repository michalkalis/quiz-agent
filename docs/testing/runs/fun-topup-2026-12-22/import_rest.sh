#!/usr/bin/env zsh
RUN=${0:A:h}; cd $RUN
(./import_wave.sh fun4-en) & (./import_wave.sh fun4-uk; ./import_wave.sh fun5-uk) & (./import_wave.sh fun2-sk; ./import_wave.sh fun4-sk) & (./import_wave.sh fun2-cs; ./import_wave.sh fun4-cs) & wait
echo "ALL IMPORTS DONE $(date '+%H:%M')" >> logs/import-waves.log
