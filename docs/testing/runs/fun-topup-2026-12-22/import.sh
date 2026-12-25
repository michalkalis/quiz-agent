#!/usr/bin/env zsh
# approved-<wave>_<cat>.json -> prod (Hetzner, SSH tunnel). Rows that clear every gate and the fact-check become
# approved, the rest pending_review (beta only). Everything on the Claude subscription (founder 2026-12-22: use the
# subscription), paid spot checks off; only the search embeddings go to OpenAI (fractions of a cent).
# Usage: import.sh <file> [--dry-run | --execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}; MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py --factcheck subscription --paid-sample 0 \
  --json-path $RUN/$1 --database-url "$DB" $MODE 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
