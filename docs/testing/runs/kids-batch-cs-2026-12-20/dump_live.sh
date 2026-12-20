#!/usr/bin/env zsh
# READ-ONLY: dump every Czech kids question in prod (any status) to live-cs-kids.json for the duplicate check, and
# print the kids counts per language, topic and status. Read-only transaction; nothing is written.
# Same tunnel and config loading as kids-trial-2026-12-20/dump_live.sh.
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export LIVE_DSN="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
$MAIN/.venv/bin/python $RUN/dump_live.py "$@"
