#!/usr/bin/env zsh
# Ukrainian family questions (2026-12-15): kids/kids46-uk.json, kids79-uk.json, kids1012-uk.json -> prod (Hetzner, SSH tunnel).
# Written by Opus writers, each file read by an independent Opus editor against the sources. Not rated by the founder:
# forced `pending_review` (beta only). Naturalness check on the subscription; embeddings on OpenAI (fractions of a cent).
# Usage: kids_import.sh --dry-run | --execute
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $MAIN/apps/quiz-pack-api
for f in kids46 kids79 kids1012; do
  $MAIN/.venv/bin/python scripts/import_questions_json.py --json-path $RUN/kids/$f-uk.json \
    --review-status pending_review --database-url "$DB" $1 2>&1 | grep -v "Pydantic\|BaseModel"
done
