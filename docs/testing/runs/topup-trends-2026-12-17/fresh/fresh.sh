#!/usr/bin/env zsh
# Fresh entertainment on the Claude subscription (copy of ../fresh-session-2026-11-19 flow): seeds-<lang>.json ->
# the weekly job's own filters, generation, post-filters and import into prod (SSH tunnel). Paid Anthropic and
# OpenRouter keys are blanked; OpenAI stays for embeddings (cents).
# Usage: fresh.sh <lang> <count> [--dry-run]
set -u
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
unset OPENROUTER_API_KEY; export ANTHROPIC_API_KEY=sk-ant-invalid-subscription-only-run  # the role check wants it set; a real paid call would fail loudly
nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod > /dev/null 2>&1 & sleep 6; }
export DATABASE_URL="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
export LLM_GATEWAY=session PYTHONPATH=$MAIN/apps/quiz-pack-api:$MAIN/packages/shared
cd $MAIN/apps/quiz-pack-api && $MAIN/.venv/bin/python $RUN/run_fresh.py --languages $1 --count $2 ${3:-} 2>&1 | grep -v "Pydantic\|BaseModel\|Warning\|warnings.warn"
