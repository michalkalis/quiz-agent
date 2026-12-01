#!/usr/bin/env zsh
# READ-ONLY prod query helper: q.sh "<sql>"
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export LIVE_DSN="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')"
$MAIN/.venv/bin/python $RUN/q.py "$1"
