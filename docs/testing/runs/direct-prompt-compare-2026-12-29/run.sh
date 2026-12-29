#!/usr/bin/env zsh
# #261 (plain, direct questions): old against new generator wording, same models, same themes, blind.
# Subscription only (paid keys blanked), dry run, nothing imported. Resumable. CODE_OLD / CODE_NEW = exports of the two prompt states.
# run.sh <sk|en|kids> <first> <last>
set -u
SET=$1; LANG_=${1/kids/sk}
RUN=${0:A:h}; MAIN=${RUN:h:h:h:h}; PY=$MAIN/.venv/bin/python; LOG=$RUN/logs/run-$SET.log
set -a; source $MAIN/.env; set +a
export OPENAI_API_KEY=sk-invalid-subscription-only-run; unset ANTHROPIC_API_KEY OPENROUTER_API_KEY
export LLM_GATEWAY=session ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5-6 GEN_PLAIN_STEM=1 GEN_CHECKED_CLAIMS=1 \
  LLM_ROLE_GEN=claude-opus-5-6 GENERATION_MODEL=claude-opus-5-6 GEN_ALT_SHARE=0 \
  LLM_ROLE_CRITIQUE=claude-opus-5-5 CRITIQUE_MODEL=claude-opus-5-5 LLM_ROLE_FACTCHECK=claude-sonnet-5-5 \
  LLM_ROLE_DEDUP_JUDGE=claude-sonnet-5-5 VERIFY_MODEL=claude-opus-5-5 ANSWERABILITY_CHECK=1 \
  TOPICALITY_CLASSIFICATION=0 EXPIRY_CLASSIFICATION=0 CASUAL_PLAYER_GATE=off JUDGE_GATE=0 BEST_OF_N=0 \
  GEN_HOUSE_STYLE=1 GEN_HOUSE_STYLE_V2=1 NATURALNESS_CHECK=1
for i in $(seq $2 $3); do for ARM in old new; do
  tag=$ARM-$SET-$i; out=$RUN/gen/$tag.json; [ -s $out ] && continue
  CODE=$CODE_OLD; [ $ARM = new ] && CODE=$CODE_NEW
  export API=$CODE/apps/quiz-pack-api PYTHONPATH=$CODE/apps/quiz-pack-api:$CODE/packages/shared
  IFS=$'\t' read -r cat mcq n aud prompt theme <<< "$($PY -c "
import json; t = json.load(open('$RUN/themes.json'))['$SET'][$i-1]; rule = t.get('rule', '')
if '$LANG_' == 'en': rule = rule.replace('an ordinary Slovak adult', 'an ordinary adult')
print(t['category'] or '-', '--mcq-bias' if t.get('mcq') else '-', t['n'], t.get('audience', '-'), t['theme'] + '. Mix the levels: mostly easy and medium, at most one hard question. ' + rule, t['theme'], sep='\t')")"
  extra=(); [ "$cat" != "-" ] && extra+=(--category "$cat"); [ "$mcq" != "-" ] && extra+=($mcq)
  export AUDIENCE=${aud#-}
  for try in 1 2; do
    (cd $API && timeout 1800 $PY $RUN/gen.py --direct --dry-run --target-count $n --language $LANG_ --theme "$theme" --prompt "$prompt" \
      --per-topic-cap $n --no-judges --floor-fraction 0 --dedup-store noop $extra --out $out) > $RUN/logs/$tag.log 2>&1; rc=$?
    if grep -q -i -E "claude -p exited.*(session limit|hit your|limit reached|usage limit|quota|rate.?limit|429|529)" $RUN/logs/$tag.log; then rm -f $out; echo "QUOTA $tag stop" >> $LOG; exit 1; fi
    echo "$tag rc=$rc $(grep -E '^questions:' $RUN/logs/$tag.log) $(date '+%H:%M')" >> $LOG; [ $rc -eq 0 ] && break; rm -f $out
  done
done; done
echo "DONE $SET $2-$3" >> $LOG
