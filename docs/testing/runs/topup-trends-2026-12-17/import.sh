#!/usr/bin/env zsh
# approved-<wave>_<cat>.json -> prod (Hetzner, SSH tunnel). Rows that clear every gate and the fact-check become
# approved, the rest pending_review (beta only). Fact-check on the Claude subscription plus the paid random 10 %
# sample (founder 2026-12-09); naturalness check on the subscription; embeddings on OpenAI (cents).
# December cap for the paid sample raised to 12 USD (founder 2026-12-17, decision page).
# Usage: import.sh <file> [--dry-run | --execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export QA_FACTCHECK_MONTHLY_CAP_USD=12 LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $MAIN/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py --factcheck subscription --paid-sample 0.1 \
  --json-path $RUN/$1 --database-url "$DB" $MODE 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
