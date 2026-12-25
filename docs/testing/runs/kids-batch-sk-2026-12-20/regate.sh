#!/usr/bin/env zsh
# gates-v2 on the rows just imported (pending, no gates record): the same route as kids-regate-2026-12-20.
# Opus on the Claude subscription approves, paid sample 0 (December paid cap used up). Ids = <ids file>.
# Usage: regate.sh <ids file> [--dry-run | --execute]
set -u
RUN=${0:A:h}; REPO=${RUN:h:h:h:h}; MAIN=/Users/agent/code/quiz-agent; MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$REPO/apps/quiz-pack-api:$REPO/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $REPO/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/regate_unchecked_pending.py --factcheck subscription --paid-sample 0 \
  --include-ungated --ids-file $RUN/$1 --database-url "$DB" $MODE 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
