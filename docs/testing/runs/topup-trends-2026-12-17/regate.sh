#!/usr/bin/env zsh
# Re-gate pending rows whose fact-check never ran (fresh entertainment of 12-17 landed unchecked: the weekly job uses
# the paid check and the cap was reached). Opus on the subscription approves, paid 10 % sample, cap 12 USD (founder 12-17).
# Usage: regate.sh [--dry-run | --execute] [extra args, e.g. --language sk]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; MODE=${1:---dry-run}; shift 2>/dev/null
set -a; source $MAIN/.env; set +a
export QA_FACTCHECK_MONTHLY_CAP_USD=12 LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
cd $MAIN/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/regate_unchecked_pending.py --database-url "$DB" \
  --factcheck subscription --paid-sample 0.1 $MODE "$@" 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
