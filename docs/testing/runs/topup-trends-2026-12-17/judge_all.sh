#!/usr/bin/env zsh
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
export PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
for l in sk cs; do $MAIN/.venv/bin/python $RUN/judge.py $l >> $RUN/logs/judge.log 2>&1 & done; wait
for l in en uk; do $MAIN/.venv/bin/python $RUN/judge.py $l >> $RUN/logs/judge.log 2>&1 & done; wait
echo "JUDGE DONE $(date '+%H:%M')" >> $RUN/logs/judge.log
