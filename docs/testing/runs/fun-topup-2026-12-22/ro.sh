#!/usr/bin/env zsh
# READ-ONLY runner: opens the SSH tunnel and runs a python file of this folder with LIVE_DSN set. Usage: ro.sh <file.py> [args]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export LIVE_DSN="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > $RUN/logs/tunnel.log 2>&1 & sleep 6; }
F=$1; shift; $MAIN/.venv/bin/python $RUN/$F "$@"
