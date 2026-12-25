#!/usr/bin/env zsh
# #261 step 4: 500 native uk questions under the plain-question rule (on by default
# since PR #1217), 2 per theme, dry run (no DB writes), always LLM_GATEWAY=session.
# Same settings as ../uk-plain-pilot-2026-12-13/run.sh, plus a forced category per
# theme (null = model classifies), a difficulty sentence in the prompt, and a weekly
# usage check every 50 themes (stops at 80 %). One job at a time; resumable: a
# theme with a non-empty t<i>.json is skipped. Usage: run.sh [first] [last]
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
THEMES=${THEMES:-$RUN/themes.json}; PREFIX=${PREFIX:-t}
FIRST=${1:-1}; LAST=${2:-$($PY -c "import json; print(len(json.load(open('$THEMES'))['themes']))")}
usage() { claude -p "/usage" 2>/dev/null | grep -o "Current week (all models): [0-9]*%" | grep -o "[0-9]*" | head -1; }
U=$(usage); echo "USAGE start ${U:-?}% $(date '+%H:%M')" >> $RUN/run.log
ran=0; waits=0
for i in $(seq $FIRST $LAST); do
  [ -s $RUN/$PREFIX$i.json ] && continue
  IFS=$'\t' read -r cat mcq prompt theme <<< "$($PY -c "
import json; t = json.load(open('$THEMES'))['themes'][$i-1]
lvl = {'easy': 'Both questions easy: facts most adults have heard of.',
       'mixed': 'One easy question and one medium question.',
       'medium': 'Both questions of medium difficulty.',
       'hard': 'Both questions hard: for players who know the subject well, still with one clear answer.'}[t['level']]
print(t['category'] or '-', '--mcq-bias' if t.get('mcq') else '-', t['theme'] + '. ' + lvl, t['theme'], sep='\t')")"
  extra=(); [ "$cat" != "-" ] && extra+=(--category "$cat"); [ "$mcq" != "-" ] && extra+=($mcq)
  while true; do
    (cd $API && $PY scripts/generate_pack.py --direct --dry-run --target-count 2 --language uk \
       --theme "$theme" --prompt "$prompt" --per-topic-cap 2 --no-judges --floor-fraction 0 \
       --dedup-store noop $extra --out $RUN/$PREFIX$i.json) > $RUN/$PREFIX$i.log 2>&1
    rc=$?
    if grep -q -i -E "invalid-subscription-only|incorrect api key" $RUN/$PREFIX$i.log; then
      rm -f $RUN/$PREFIX$i.json
      echo "STOP $PREFIX$i: a paid-API call, see $PREFIX$i.log $(date '+%H:%M')" >> $RUN/run.log; exit 1
    fi
    if grep -q -i -E "session limit|hit your|limit reached|usage limit|quota|rate.?limit| 429| 529" $RUN/$PREFIX$i.log; then
      rm -f $RUN/$PREFIX$i.json; waits=$((waits+1))
      [ $waits -gt 24 ] && { echo "QUOTA $PREFIX$i gave up" >> $RUN/run.log; exit 1; }
      echo "QUOTA $PREFIX$i wait 30 min ($waits) $(date '+%H:%M')" >> $RUN/run.log; sleep 1800; continue
    fi
    echo "$PREFIX$i rc=$rc $(grep -E '^questions:' $RUN/$PREFIX$i.log) $(date '+%H:%M')" >> $RUN/run.log; break
  done
  ran=$((ran+1))
  if [ $((ran % 50)) -eq 0 ]; then
    U=$(usage); echo "USAGE after $ran themes: ${U:-?}% $(date '+%H:%M')" >> $RUN/run.log
    [ -n "$U" ] && [ $U -ge 80 ] && { echo "STOP weekly usage ${U}% >= 80 %" >> $RUN/run.log; exit 2; }
  fi
done
U=$(usage); echo "USAGE end ${U:-?}% $(date '+%H:%M')" >> $RUN/run.log
echo "DONE $FIRST-$LAST" >> $RUN/run.log
