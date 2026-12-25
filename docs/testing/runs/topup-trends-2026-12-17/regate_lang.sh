#!/usr/bin/env zsh
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; MODE=${1:---dry-run}; shift 2>/dev/null
set -a; source $MAIN/.env; set +a
export QA_FACTCHECK_MONTHLY_CAP_USD=12 LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
cd $MAIN/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/regate_language_held.py --fixes-file $RUN/fixes-fun1-language.json --database-url "$DB" \
  --factcheck subscription --paid-sample 0.1 $MODE "$@" 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
