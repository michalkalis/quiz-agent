#!/usr/bin/env zsh
# #236 — family section: import the 4-6 mixed-shape pilot (sk) into prod (Hetzner, via SSH tunnel).
# import-approved.json: 14 questions the founder rated 5/5 (reviewed_by=michal) -> forced `approved`.
# import-pending.json: 23 unrated questions -> forced `pending_review` (TestFlight only).
# Left out: dino-01 (founder 2/5, misleading), fuj-10 (second sneezing question), fuj-19 (unknown word).
# NATURALNESS_CHECK=0: no autofix may rewrite founder-approved text; LLM_GATEWAY=session anyway.
# Embeddings go to OpenAI (fractions of a cent), the only paid call.
# Usage: run_import.sh --dry-run | --execute
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
WT=${WT:-$RUN/../../../..}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=0 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api
$MAIN/.venv/bin/python scripts/import_questions_json.py --json-path $RUN/import-approved.json \
  --review-status approved --database-url "$DB" $1 2>&1 | grep -v "Pydantic\|BaseModel"
$MAIN/.venv/bin/python scripts/import_questions_json.py --json-path $RUN/import-pending.json \
  --review-status pending_review --database-url "$DB" $1 2>&1 | grep -v "Pydantic\|BaseModel"
