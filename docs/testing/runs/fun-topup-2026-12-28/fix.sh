#!/usr/bin/env zsh
# Reviewed text fixes through the approval gates, fact-check on the subscription. Usage: fix.sh <fixes.json> [--execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}; F=$1; shift
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/apply_reviewed_fixes.py --fixes-file $RUN/$F --database-url "$DB" \
  --reason founder_approved_wording --applied-by agent --out $RUN/critic/applied.jsonl --factcheck subscription --paid-sample 0 "$@" 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
