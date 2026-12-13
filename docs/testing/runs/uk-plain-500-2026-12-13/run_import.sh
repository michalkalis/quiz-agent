#!/usr/bin/env zsh
# #261 step 4: import merged-uk.json into prod (Hetzner, via SSH tunnel). NOT run yet:
# the founder decides when. Dry run by default; --execute writes.
# Review status per row (auto): rows that clear every uk gate and the fact-check become
# approved, the rest pending_review (TestFlight only). Fact-check on the Claude
# subscription with the paid gpt-5-mini sample (founder 2026-12-09); the naturalness
# check also runs on the subscription. The importer embeds rows on OpenAI (paid, cents).
# Usage: run_import.sh [--dry-run | --execute]
set -u
RUN=${0:A:h}; WT=${RUN:h:h:h:h}; MAIN=/Users/agent/code/quiz-agent
MODE=${1:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > $RUN/tunnel.log 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py \
  --json-path $RUN/merged-uk.json --database-url "$DB" --factcheck subscription $MODE 2>&1 | grep -v "Pydantic\|BaseModel"
