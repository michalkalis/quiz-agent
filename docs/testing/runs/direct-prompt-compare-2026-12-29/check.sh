#!/usr/bin/env zsh
# Blind checks of the mixed questions, subscription only, all at once: decoration, facts, fun and clarity.
set -u; RUN=${0:A:h}; MAIN=${RUN:h:h:h:h}; PY=$MAIN/.venv/bin/python; API=$CODE_NEW/apps/quiz-pack-api
export OPENAI_API_KEY=sk-invalid-subscription-only-run ANTHROPIC_API_KEY= OPENROUTER_API_KEY= LLM_GATEWAY=session PYTHONPATH=$API:$CODE_NEW/packages/shared
$PY $RUN/prep.py; cd $API
$PY $RUN/../direct-questions-2026-12-29/scan.py $RUN/check-input.json $RUN/scan.json > $RUN/logs/scan.log 2>&1 &
$PY scripts/factcheck_recheck_subscription.py --input $RUN/check-input.jsonl --out $RUN/check-results.jsonl --model session:claude-opus-5-5 > $RUN/logs/facts.log 2>&1 &
for s in sk en kids; do $PY $RUN/judge.py $s > $RUN/logs/judge-$s.log 2>&1 & done; wait
tail -n 2 $RUN/logs/{scan,facts,judge-*}.log
