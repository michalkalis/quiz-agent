#!/usr/bin/env zsh
# Czech kids batch 2026-12-20 -> prod (Hetzner, SSH tunnel). Same importer and env as the earlier runs
# (uk-extra-kids-2026-12-15/extra_import.sh, kids-older-pilot-2026-12-06/run_import.sh).
# --review-status approved = the approval request (writer rows carry no pipeline fact-check record): it never
# approves by itself, every row goes through gates-v2 (source quality, cs language gate, whole-question fact-check)
# and only passes become approved (reviewed_by=machine:gates-v2); the rest land pending_review with their record.
# Fact-check on the Claude subscription only, paid sample 0 (December paid cap used up); LLM_GATEWAY=session keeps
# the language/naturalness checks and the explanation repair on the subscription. Embeddings on OpenAI (cents).
# Usage: import.sh <questions file> --dry-run | --execute
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py --factcheck subscription --paid-sample 0 \
  --review-status approved --json-path $RUN/$1 --database-url "$DB" $2 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
