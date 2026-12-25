#!/usr/bin/env zsh
# Top-up 2026-12-08 (#242): Harry Potter sk/cs/en and Animation cs/en below the 60-question minimum; copied from the Christmas run. One stream per language; themes run in order so each one sees
# what the cell already holds (prompt.py builds the avoid list). Dry run, JSON only, no DB writes. Subscription only.
# Usage: run.sh <lang> [N-per-theme] [only-cat] [round]    e.g. run.sh sk 11 | run.sh cs 4 extra-dune 1 (top-up t1)
# Resumable: skips existing gen files. Hung `claude -p` calls are killed by `timeout` after 30 min and retried.
set -u
lang=uk; CATLIST=$1; R=${2:-}; ONLY=x; STOP_AT=${STOP_AT:-78}
RUN=${0:A:h}; REPO=${RUN:h:h:h:h}; API=$REPO/apps/quiz-pack-api; MAIN=/Users/agent/code/quiz-agent
set -a; source $MAIN/.env; set +a
export OPENAI_API_KEY=sk-invalid-subscription-only-run; unset ANTHROPIC_API_KEY OPENROUTER_API_KEY
usage() { claude -p "/usage" 2>/dev/null | grep -o "Current week (all models): [0-9]*%" | grep -o "[0-9]*" | head -1; }
export LLM_GATEWAY=session GEN_PLAIN_STEM=1
export LLM_ROLE_GEN=claude-opus-5-5 GENERATION_MODEL=claude-opus-5-5 GEN_ALT_SHARE=0 \
  LLM_ROLE_CRITIQUE=claude-opus-5-5 CRITIQUE_MODEL=claude-opus-5-5 LLM_ROLE_FACTCHECK=claude-sonnet-5-5 \
  LLM_ROLE_DEDUP_JUDGE=claude-sonnet-5-5 VERIFY_MODEL=claude-opus-5-5 ANSWERABILITY_CHECK=1 \
  TOPICALITY_CLASSIFICATION=0 EXPIRY_CLASSIFICATION=0 CASUAL_PLAYER_GATE=off JUDGE_GATE=0 BEST_OF_N=0 \
  GEN_HOUSE_STYLE=1 GEN_HOUSE_STYLE_V2=1 NATURALNESS_CHECK=1
export PYTHONPATH=$API:$REPO/packages/shared PY=$MAIN/.venv/bin/python
LOG=$RUN/logs/run-${CATLIST// /_}.log
CATS=(${=CATLIST})
FROM=${FROM:-1}
for cat in $CATS; do
  n=6; [ $cat = extra-harry-potter ] && n=10; [ $cat = extra-superheroes ] && n=13
  $PY -c "import json,sys; sys.exit(0 if '$lang' in json.load(open('$RUN/themes.json'))['$cat'] else 1)" || continue
  T=$($PY -c "import json; print(len(json.load(open('$RUN/themes.json'))['$cat']['$lang']))")
  for i in $(seq $FROM $T); do
    tag=$cat-$lang-$i; [ -n "$R" ] && tag=$cat-$lang-t$R-$i
    out=$RUN/gen/$tag.json; [ -s $out ] && continue
    U=$(usage); [ -n "$U" ] && [ $U -ge $STOP_AT ] && { echo "STOP weekly usage ${U}% >= ${STOP_AT}% before $tag $(date '+%H:%M')" >> $LOG; exit 2; }
    theme=$($PY -c "import json; print(json.load(open('$RUN/themes.json'))['$cat']['$lang'][$i-1])")
    tries=0; waits=0
    while true; do
      prompt=$($PY $RUN/prompt.py $cat $lang $i $R)
      (cd $API && timeout 1800 $PY scripts/generate_pack.py --direct --dry-run --target-count $n --language $lang \
         --theme "$theme" --prompt "$prompt" --per-topic-cap $n --no-judges --floor-fraction 0 \
         --dedup-store noop --out $out) > $RUN/gen/$tag.log 2>&1
      rc=$?
      if grep -q -i -E "invalid-subscription-only|incorrect api key" $RUN/gen/$tag.log; then rm -f $out; echo "STOP $tag: paid-API call $(date '+%H:%M')" >> $LOG; exit 1; fi
      if grep -q -i -E "claude -p exited.*(session limit|hit your|limit reached|usage limit|quota|rate.?limit|429|529)" $RUN/gen/$tag.log; then
        rm -f $out; waits=$((waits+1))
        [ $waits -gt 24 ] && { echo "QUOTA $tag gave up" >> $LOG; exit 1; }
        echo "QUOTA $tag wait 30 min ($waits) $(date '+%H:%M')" >> $LOG; sleep 1800; continue
      fi
      if [ $rc -ne 0 ] && [ $tries -lt 2 ]; then
        tries=$((tries+1)); rm -f $out; echo "$tag rc=$rc retry $tries $(date '+%H:%M')" >> $LOG; continue
      fi
      echo "$tag rc=$rc $(grep -E '^questions:' $RUN/gen/$tag.log) $(date '+%H:%M')" >> $LOG; break
    done
  done
done
echo "DONE $CATLIST $R $(date '+%H:%M')" >> $LOG
