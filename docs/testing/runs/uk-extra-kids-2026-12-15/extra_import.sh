#!/usr/bin/env zsh
# Ukrainian extra categories (2026-12-15): approved-<cat>-uk.json (after review.py + merge.py) -> prod (Hetzner, SSH tunnel).
# Review status per row (auto): rows that clear every uk gate and the fact-check become approved, the rest
# pending_review (beta only). Fact-check on the Claude subscription with the paid gpt-5-mini sample (founder 2026-12-09);
# naturalness check on the subscription; embeddings on OpenAI (cents).
# Usage: extra_import.sh <cat> [--dry-run | --execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
CAT=$1; MODE=${2:---dry-run}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $MAIN/apps/quiz-pack-api && $MAIN/.venv/bin/python scripts/import_questions_json.py \
  --json-path $RUN/approved-$CAT-uk.json --database-url "$DB" --factcheck subscription $MODE 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
