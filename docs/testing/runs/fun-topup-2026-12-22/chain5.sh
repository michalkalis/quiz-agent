#!/usr/bin/env zsh
RUN=${0:A:h}; cd $RUN; export STOP_AT=85
./run_n.sh uk fun5-uk 1 8 & ./run_n.sh uk fun5-uk 9 16 & wait; ./review_wave.sh fun5-uk uk
