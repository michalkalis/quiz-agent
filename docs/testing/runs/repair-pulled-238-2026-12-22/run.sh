#!/usr/bin/env zsh
# Repair of the questions pulled by the December fact-check (#238). Subscription only.
# Usage: run.sh <en|sk|cs> [extra args, e.g. --limit 2 --execute]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${WT:-/Users/agent/code/qa-repair-746}
set -a; source $MAIN/.env; set +a
DSN="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')"
unset OPENAI_API_KEY ANTHROPIC_API_KEY OPENROUTER_API_KEY ANTHROPIC_AUTH_TOKEN
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > $RUN/tunnel.log 2>&1 & sleep 6; }
LANG_=$1; shift
cd $WT/apps/quiz-pack-api
PYTHONPATH=$WT/packages/shared:. $MAIN/.venv/bin/python scripts/repair_pulled_explanations.py \
  --database-url "$DSN" --out $RUN/work-$LANG_.jsonl --language $LANG_ --actor repair-pulled-238-2026-12-22 "$@"
