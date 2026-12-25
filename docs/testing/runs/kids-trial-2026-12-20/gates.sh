#!/usr/bin/env zsh
# READ-ONLY gates on questions.json: kids length caps, then gates-v2 (source quality, sk language gate on Opus,
# whole-question fact-check on Opus) on the Claude subscription. Paid sample 0 and a spend counter that refuses
# every reservation, so no paid fact-check can run; .env is NOT loaded and the paid keys are blanked, so any step
# that would reach a paid API fails loudly instead of spending. No database, no import. Output gates.json.
set -u
RUN=${0:A:h}; REPO=${RUN:h:h:h:h}; MAIN=/Users/agent/code/quiz-agent
unset ANTHROPIC_API_KEY OPENROUTER_API_KEY DATABASE_URL PROD_DATABASE_URL
export OPENAI_API_KEY=sk-invalid-subscription-only-run LLM_GATEWAY=session
export PYTHONPATH=$REPO/apps/quiz-pack-api:$REPO/packages/shared
cd $REPO/apps/quiz-pack-api && $MAIN/.venv/bin/python $RUN/gates.py 2>&1 | grep -v "Pydantic\|BaseModel\|warnings.warn" | tee $RUN/logs/gates.log
