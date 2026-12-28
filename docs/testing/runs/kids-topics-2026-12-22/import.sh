#!/usr/bin/env zsh
# questions.json -> prod (Hetzner, SSH tunnel). Hand-written rows carry no pipeline fact-check record, so they go in as a
# gated approval request (`--review-status approved`, the kids pilots' route): a row becomes approved
# (reviewed_by=machine:gates-v2) only if it clears gates-v2 (source quality, whole-question fact-check by Opus on the
# Claude subscription); the rest stay pending_review with their gates record. Paid sample 0: the December paid
# fact-check cap is used up, so no paid check may run. LLM_GATEWAY=session. Embeddings on OpenAI (fractions of a cent).
# Usage: import.sh <questions file> [--dry-run | --execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}; F=$1 MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py --json-path $RUN/$F \
  --review-status approved --factcheck subscription --paid-sample 0 --database-url "$DB" $MODE 2>&1 \
  | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
