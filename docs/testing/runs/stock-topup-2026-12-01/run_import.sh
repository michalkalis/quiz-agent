#!/usr/bin/env zsh
# Import the reviewed stock top-up (en sports + food-everyday) into prod (Hetzner, via SSH tunnel).
# Review status = the importer's default `auto` (#177 machine gates): a row with zero findings lands
# approved (machine:gates-v2), anything flagged lands pending_review (TestFlight only). No forced status.
# LLM_GATEWAY=session so any naturalness check runs on the subscription; embeddings go to OpenAI (fractions of a cent).
# Usage: run_import.sh --dry-run | --execute
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
WT=${WT:-/private/tmp/claude-502/-Users-agent-code-quiz-agent/ea81a761-4b86-407c-92f0-60d0e7406776/scratchpad/wt}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > $RUN/tunnel.log 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py \
  --json-path $RUN/merged-en.json --database-url "$DB" $1 2>&1 | grep -v "Pydantic\|BaseModel"
