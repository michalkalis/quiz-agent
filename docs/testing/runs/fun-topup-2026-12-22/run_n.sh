#!/usr/bin/env zsh
# Top-up 2026-12-17 (founder: new questions, new and trending themes, all languages, Ukrainian first).
# Copy of ../uk-plain-500-2026-12-13/run.sh with the language and the wave as arguments. 2 questions per theme,
# dry run (no DB writes), Claude subscription only: the paid keys from .env are blanked after sourcing, so a step
# that would reach a paid API fails loudly in the log instead of spending.
# Themes: themes-<wave>.json ({"themes": [{category, level, theme, mcq}]}), output gen/<wave>-<i>.json.
# Several streams may run side by side on disjoint index ranges. Resumable: a non-empty output file is skipped.
# Weekly usage is read every 10 themes; at STOP_AT % or more the stream stops (exit 2).
# Usage: run.sh <lang> <wave> [first] [last]      e.g. run.sh uk uk1 1 40
set -u
LANG_=$1; WAVE=$2
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent; WT=${RUN:h:h:h:h}; API=$WT/apps/quiz-pack-api
set -a; source $MAIN/.env; set +a
export OPENAI_API_KEY=sk-invalid-subscription-only-run
unset ANTHROPIC_API_KEY OPENROUTER_API_KEY
export LLM_GATEWAY=session GEN_PLAIN_STEM=1
export LLM_ROLE_GEN=claude-opus-5-5 GENERATION_MODEL=claude-opus-5-5 GEN_ALT_SHARE=0 \
  LLM_ROLE_CRITIQUE=claude-opus-5-5 CRITIQUE_MODEL=claude-opus-5-5 LLM_ROLE_FACTCHECK=claude-sonnet-5-5 \
  LLM_ROLE_DEDUP_JUDGE=claude-sonnet-5-5 VERIFY_MODEL=claude-opus-5-5 ANSWERABILITY_CHECK=1 \
  TOPICALITY_CLASSIFICATION=0 EXPIRY_CLASSIFICATION=0 CASUAL_PLAYER_GATE=off JUDGE_GATE=0 BEST_OF_N=0 \
  GEN_HOUSE_STYLE=1 GEN_HOUSE_STYLE_V2=1 NATURALNESS_CHECK=1
export PYTHONPATH=$API:$WT/packages/shared PY=$MAIN/.venv/bin/python
THEMES=$RUN/themes-$WAVE.json; STOP_AT=${STOP_AT:-88}
FIRST=${3:-1}; LAST=${4:-$($PY -c "import json; print(len(json.load(open('$THEMES'))['themes']))")}
LOG=$RUN/logs/run-$WAVE-$FIRST-$LAST.log; mkdir -p $RUN/gen $RUN/logs
usage() { (cd /tmp && timeout 90 claude -p "/usage" 2>/dev/null) | grep -o "Current week (all models): [0-9]*%" | grep -o "[0-9]*" | head -1; }
ran=0; waits=0
for i in $(seq $FIRST $LAST); do
  out=$RUN/gen/$WAVE-$i.json; [ -s $out ] && continue
  if [ $((ran % 10)) -eq 0 ]; then
    U=$(usage); echo "usage ${U:-?}% before $WAVE-$i $(date '+%H:%M')" >> $LOG
    [ -n "$U" ] && [ $U -ge $STOP_AT ] && { echo "STOP weekly usage ${U}% >= ${STOP_AT}%" >> $LOG; exit 2; }
  fi
  IFS=$'\t' read -r cat mcq n prompt theme <<< "$($PY -c "
import json; t = json.load(open('$THEMES'))['themes'][$i-1]
lvl = {'allEasy': 'Every question easy.', 'spread': 'Mix the levels: mostly easy and medium, at most one hard question.',
       'easy': 'Both questions easy: facts most adults have heard of.',
       'mixed': 'One easy question and one medium question.',
       'medium': 'Both questions of medium difficulty.',
       'hard': 'Both questions hard: for players who know the subject well, still with one clear answer.'}[t['level']]
print(t['category'] or '-', '--mcq-bias' if t.get('mcq') else '-', t.get('n', 2), t['theme'] + '. ' + lvl + ' ' + t.get('rule', ''), t['theme'], sep='\t')")"
  extra=(); [ "$cat" != "-" ] && extra+=(--category "$cat"); [ "$mcq" != "-" ] && extra+=($mcq)
  tries=0
  while true; do
    (cd $API && timeout 1800 $PY scripts/generate_pack.py --direct --dry-run --target-count $n --language $LANG_ \
       --theme "$theme" --prompt "$prompt" --per-topic-cap $n --no-judges --floor-fraction 0 \
       --dedup-store noop $extra --out $out) > $RUN/gen/$WAVE-$i.log 2>&1
    rc=$?
    if grep -q -i -E "invalid-subscription-only|incorrect api key" $RUN/gen/$WAVE-$i.log; then
      rm -f $out; echo "STOP $WAVE-$i: a paid-API call $(date '+%H:%M')" >> $LOG; exit 1
    fi
    if grep -q -i -E "claude -p exited.*(session limit|hit your|limit reached|usage limit|quota|rate.?limit|429|529)" $RUN/gen/$WAVE-$i.log; then
      rm -f $out; waits=$((waits+1))
      [ $waits -gt 12 ] && { echo "QUOTA $WAVE-$i gave up" >> $LOG; exit 1; }
      echo "QUOTA $WAVE-$i wait 30 min ($waits) $(date '+%H:%M')" >> $LOG; sleep 1800; continue
    fi
    if [ $rc -ne 0 ] && [ $tries -lt 1 ]; then tries=$((tries+1)); rm -f $out; echo "$WAVE-$i rc=$rc retry $(date '+%H:%M')" >> $LOG; continue; fi
    echo "$WAVE-$i rc=$rc $(grep -E '^questions:' $RUN/gen/$WAVE-$i.log) $(date '+%H:%M')" >> $LOG; break
  done
  ran=$((ran+1))
done
echo "DONE $WAVE $FIRST-$LAST $(date '+%H:%M')" >> $LOG
