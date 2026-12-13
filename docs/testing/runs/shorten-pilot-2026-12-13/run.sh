#!/usr/bin/env zsh
# #261 shorten pilot: read-only plan from prod + rewrite on the subscription. No DB writes.
set -u
RUN=${0:A:h}; WT=${RUN:h:h:h:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export OPENAI_API_KEY=sk-invalid-subscription-only-run ANTHROPIC_API_KEY= OPENROUTER_API_KEY=
export LLM_GATEWAY=session PYTHONPATH=$WT/apps/quiz-pack-api:$WT/packages/shared
DB="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > $RUN/tunnel.log 2>&1 & sleep 6; }
cd $WT/apps/quiz-pack-api
PY=$MAIN/.venv/bin/python; S=($PY scripts/shorten_questions.py)
case $1 in
  plan-all) $S[@] plan --database-url "$DB" --out $RUN/all.json ;;
  plan) $S[@] plan --database-url "$DB" --out $RUN/pilot.json --kinds question --languages en,sk,cs --held-only --quota en=40,sk=20,cs=10 ;;
  rewrite) $S[@] rewrite --worklist $RUN/pilot.json ${@:2} ;;
  report) $S[@] report --worklist $RUN/pilot.json --md $RUN/pairs.md ;;
esac
