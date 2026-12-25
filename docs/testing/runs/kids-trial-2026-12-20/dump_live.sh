#!/usr/bin/env zsh
# READ-ONLY: dump every Slovak kids question in prod (any status) to live-sk-kids.json for the duplicate check.
# Read-only transaction; nothing is written. Same tunnel and config loading as earlier runs.
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export LIVE_DSN="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
$MAIN/.venv/bin/python $RUN/dump_live.py
