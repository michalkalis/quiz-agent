#!/usr/bin/env zsh
# Wave fun10-uk: generation (4 streams), fun gate, review, blind rating, merge, twins. Nothing is written to the database.
RUN=${0:A:h}; cd $RUN; export STOP_AT=${STOP_AT:-80}; W=fun10-uk; N=90
for i in 0 1 2 3; do ./run_n.sh uk $W $((N*i/4+1)) $((N*(i+1)/4)) & done; wait
PARW=3 ./review_wave.sh $W uk
WT=${RUN:h:h:h:h}; export PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
/Users/agent/code/quiz-agent/.venv/bin/python twins.py $W uk
