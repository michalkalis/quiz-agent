#!/usr/bin/env zsh
# Read-only audit of question wording. Paid keys blanked: subscription only. run.sh <script.py> args...
set -u
MAIN=${0:A:h:h:h:h:h}; D=${0:A:h}
export OPENAI_API_KEY=sk-invalid-subscription-only-run ANTHROPIC_API_KEY= OPENROUTER_API_KEY= LLM_GATEWAY=session
export PYTHONPATH=$CODE/apps/quiz-pack-api:$CODE/packages/shared
$MAIN/.venv/bin/python $D/$1 ${@:2}
