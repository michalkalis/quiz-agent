#!/usr/bin/env zsh
# Run a python file of this folder with the repo paths. Usage: py.sh <file.py> [args]
RUN=${0:A:h}; WT=${RUN:h:h:h:h}; export PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared; F=$1; shift; exec /Users/agent/code/quiz-agent/.venv/bin/python $RUN/$F "$@"
