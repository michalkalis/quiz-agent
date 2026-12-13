#!/usr/bin/env zsh
# #261 plain-stem pilot: 15 themes x 2 native uk questions, dry run (no DB writes),
# always LLM_GATEWAY=session, GEN_PLAIN_STEM=1. Same settings as
# ../uk-corpus-2026-11-19/run.sh, one job at a time.
# Subscription only: the paid keys from .env are blanked after sourcing, so any
# step that would reach a paid API fails loudly in the log instead of spending.
set -u
RUN=${0:A:h}; REPO=${RUN:h:h:h:h}; API=$REPO/apps/quiz-pack-api; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export OPENAI_API_KEY=sk-invalid-subscription-only-run
unset ANTHROPIC_API_KEY OPENROUTER_API_KEY
export LLM_GATEWAY=session GEN_PLAIN_STEM=1
export LLM_ROLE_GEN=claude-opus-5-5 GENERATION_MODEL=claude-opus-5-5 GEN_ALT_SHARE=0 \
  LLM_ROLE_CRITIQUE=claude-opus-5-5 CRITIQUE_MODEL=claude-opus-5-5 LLM_ROLE_FACTCHECK=claude-sonnet-5-5 \
  LLM_ROLE_DEDUP_JUDGE=claude-sonnet-5-5 VERIFY_MODEL=claude-opus-5-5 ANSWERABILITY_CHECK=1 \
  TOPICALITY_CLASSIFICATION=0 EXPIRY_CLASSIFICATION=0 CASUAL_PLAYER_GATE=off JUDGE_GATE=0 BEST_OF_N=0 \
  GEN_HOUSE_STYLE=1 GEN_HOUSE_STYLE_V2=1 NATURALNESS_CHECK=1
export PYTHONPATH=$API:$REPO/packages/shared PY=$MAIN/.venv/bin/python
N=$($PY -c "import json; print(len(json.load(open('$RUN/themes.json'))['themes']))")
for i in $(seq 1 $N); do
  [ -s $RUN/t$i.json ] && continue
  theme=$($PY -c "import json; print(json.load(open('$RUN/themes.json'))['themes'][$i-1]['theme'])")
  mcq=$($PY -c "import json; print('--mcq-bias' if json.load(open('$RUN/themes.json'))['themes'][$i-1].get('mcq') else '')")
  (cd $API && $PY scripts/generate_pack.py --direct --dry-run --target-count 2 --language uk \
     --theme "$theme" --prompt "$theme" --per-topic-cap 2 --no-judges --floor-fraction 0 \
     --dedup-store noop ${=mcq} --out $RUN/t$i.json) > $RUN/t$i.log 2>&1
  rc=$?
  if grep -q -i -E "session limit|hit your|limit reached|usage limit|quota|rate.?limit| 429| 529|invalid-subscription-only|incorrect api key" $RUN/t$i.log; then
    echo "STOP t$i: quota or a paid-API call, see t$i.log $(date '+%H:%M')" >> $RUN/run.log; exit 1
  fi
  echo "t$i rc=$rc $(grep -E '^questions:' $RUN/t$i.log) $(date '+%H:%M')" >> $RUN/run.log
done
echo "DONE" >> $RUN/run.log
