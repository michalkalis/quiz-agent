#!/usr/bin/env zsh
# en.json -> prod as pending_review (beta only), then sk and cs translations, everything on the Claude subscription.
# Usage: run.sh import --dry-run | import --execute | translate
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session NATURALNESS_CHECK=1 PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api
py() { $MAIN/.venv/bin/python "$@" 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"; }
if [[ $1 == import ]]; then
  py scripts/import_questions_json.py --json-path $RUN/en.json --review-status pending_review --database-url "$DB" $2
else
  for L in sk cs; do
    py scripts/translate_corpus.py --database-url "$DB" submit --language $L --review-status approved,pending_review --ids-file $RUN/ids.txt --limit 5 --confirm --job-id sounds-1230-$L
    py scripts/translate_corpus.py --database-url "$DB" ingest --job-id sounds-1230-$L
    py scripts/translate_corpus.py --database-url "$DB" verify --language $L --ids-file $RUN/ids.txt --limit 5 --confirm
  done
fi
