#!/usr/bin/env zsh
# Production write, founder's go-ahead 2026-12-28. CODE = a clean export of origin/main.
# apply.sh fixes <file> | apply.sh shorten <worklist> [--limit N]. Checks run on the subscription; the OpenAI key only pays for search vectors.
set -u
RUN=${0:A:h}; MAIN=${RUN:h:h:h:h}
set -a; source $MAIN/.env; set +a
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
export ANTHROPIC_API_KEY= OPENROUTER_API_KEY= LLM_GATEWAY=session PYTHONPATH=$CODE/apps/quiz-pack-api:$CODE/packages/shared
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $CODE/apps/quiz-pack-api; PY=$MAIN/.venv/bin/python
C=(--database-url "$DB" --applied-by claude-thread-2026-12-28 --factcheck subscription --paid-sample 0 --execute)
case $1 in
  fixes) $PY scripts/apply_reviewed_fixes.py --fixes-file $2 --reason ${REASON:-language_fix} --out ${OUT:-$RUN/fix/applied.jsonl} $C ;;
  sounds) $PY $RUN/sounds.py "$DB" ${@:2} ;;
  parents-tr) $PY $RUN/parents_tr.py "$DB" ${@:2} ;;
  shorten) $PY scripts/shorten_questions.py apply --worklist $RUN/$2 $C ${@:3} ;;
esac
