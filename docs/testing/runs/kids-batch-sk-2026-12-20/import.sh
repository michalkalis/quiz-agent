#!/usr/bin/env zsh
# <file>.json -> prod (Hetzner, SSH tunnel on 15432). Rows that clear the kids gates and gates-v2 become approved
# (machine:gates-v2), the rest pending_review. Fact-check ONLY on the Claude subscription (Opus), paid sample 0
# (December paid cap used up); naturalness check on the subscription (LLM_GATEWAY=session); embeddings on OpenAI
# (fractions of a cent). Code from this worktree (origin/main), venv from the main checkout.
# Usage: import.sh <file> [--dry-run | --execute]
set -u
RUN=${0:A:h}; REPO=${RUN:h:h:h:h}; MAIN=/Users/agent/code/quiz-agent; MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$REPO/apps/quiz-pack-api:$REPO/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $REPO/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py --factcheck subscription --paid-sample 0 \
  --json-path $RUN/$1 --database-url "$DB" $MODE 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
