#!/usr/bin/env zsh
# #261 (plain, direct questions), weekly batch 2. plan = read-only; rewrite = subscription only.
# Paid keys are blanked, so nothing here can bill an API. No production write in this script.
set -u
RUN=${0:A:h}; MAIN=${RUN:h:h:h:h}
set -a; source $MAIN/.env; set +a
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
export OPENAI_API_KEY=sk-invalid-subscription-only-run ANTHROPIC_API_KEY= OPENROUTER_API_KEY=
export LLM_GATEWAY=session PYTHONPATH=$CODE/apps/quiz-pack-api:$CODE/packages/shared
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
cd $CODE/apps/quiz-pack-api
PY=$MAIN/.venv/bin/python; S=($PY scripts/shorten_questions.py)
case $1 in
  plan) $S[@] plan --database-url "$DB" --out $RUN/${2:-all}.json ${@:3} ;;
  rewrite) $S[@] rewrite --worklist $RUN/batch.json --model session:claude-opus-5-5 ${@:2} ;;
  dry) $S[@] apply --worklist $RUN/batch.json --database-url "$DB" --factcheck subscription --paid-sample 0 --dry-run ;;
  report) $S[@] report --worklist $RUN/batch.json --md $RUN/pairs.md ;;
  sql) $PY $RUN/counts.py "$DB" ;;
  explain) $PY $RUN/explain_fix.py ;;
  pull) $PY $RUN/pull.py "$DB" ${@:2} ;;
  leftovers) $PY $RUN/leftovers.py "$DB" ${@:2} ;;
  rest) $PY $RUN/rest/pick.py "$DB" && $PY $RUN/../direct-questions-2026-12-29/scan.py $RUN/rest/in.json $RUN/rest/scan.json && $PY $RUN/rest/build.py "$DB" && $PY $RUN/check_all.py $RUN/rest/batch.json verify && $PY $RUN/check_all.py $RUN/rest/batch.json retry ;;
  stale) $PY $RUN/stale.py "$DB" $RUN ;;
  repair-facts) $PY $RUN/repair_facts.py ${@:2} ;;
  repair) $PY $RUN/repair.py ${@:2} ;;
  build) $PY $RUN/build.py "$DB" ;;
  check) $PY $RUN/check_all.py $RUN/$2 $3 ;;
  verify) $PY $RUN/verify_written.py "$DB" ;;
  rehearse-copy) $PY $RUN/rehearse.py copy "$DB" ;;
  rehearse) for k in 0 1 2; do $PY $RUN/rehearse.py run $k 3 & done; wait ;;
  fixes-dry) $PY scripts/apply_reviewed_fixes.py --fixes-file $RUN/fix/fixes.json --database-url "$DB" ;;
  meaning) $PY $RUN/meaning.py ${@:2} ;;
  langcheck) $PY $RUN/langcheck.py $RUN/$2 $RUN/$3 ;;
  dump) $PY $RUN/dump.py "$DB" ;;
esac
