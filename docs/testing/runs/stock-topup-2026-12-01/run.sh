#!/usr/bin/env zsh
# Stock top-up 2026-12-01: en sports + en food-everyday (#199 guard cells under 50).
# Recipe = general corpus run (docs/testing/runs/general-corpus-2026-10-15-r3/run_arm.sh: 2 questions per theme,
# pgvector dedup against prod via the SSH tunnel) with the newest manual-run pins
# (extra-categories-2026-11-22/run.sh: house style v2, naturalness check). Subscription only (LLM_GATEWAY=session).
# Code runs from a detached worktree at main (WT) so a branch switch in the shared checkout cannot change it mid-run.
# Usage: run.sh <category key in themes.json>   Dry run: JSON only, no DB writes.
set -u
CAT=$1; LANG_=en
RUN=${0:A:h}; MAIN=/Users/agent/code/quiz-agent
WT=${WT:-/private/tmp/claude-502/-Users-agent-code-quiz-agent/ea81a761-4b86-407c-92f0-60d0e7406776/scratchpad/wt}
API=$WT/apps/quiz-pack-api
set -a; source $MAIN/.env; set +a
export LLM_GATEWAY=session
export LLM_ROLE_GEN=claude-opus-5-5 GENERATION_MODEL=claude-opus-5-5 GEN_ALT_SHARE=0 \
  LLM_ROLE_CRITIQUE=claude-opus-5-5 CRITIQUE_MODEL=claude-opus-5-5 LLM_ROLE_FACTCHECK=claude-sonnet-5-5 \
  LLM_ROLE_DEDUP_JUDGE=claude-sonnet-5-5 VERIFY_MODEL=claude-opus-5-5 ANSWERABILITY_CHECK=1 \
  TOPICALITY_CLASSIFICATION=0 EXPIRY_CLASSIFICATION=0 CASUAL_PLAYER_GATE=off JUDGE_GATE=0 BEST_OF_N=0 \
  GEN_HOUSE_STYLE=1 GEN_HOUSE_STYLE_V2=1 NATURALNESS_CHECK=1
export DATABASE_URL="$(echo "${PROD_DATABASE_URL%%\?*}" | sed -E 's#@[^/]+/#@localhost:15432/#')?sslmode=disable"
export PYTHONPATH=$API:$WT/packages/shared PY=$MAIN/.venv/bin/python
THEMES=("${(@f)$($PY -c "import json; print('\n'.join(json.load(open('$RUN/themes.json'))['$CAT']))")}")
mkdir -p $RUN/gen
i=0; waits=0
for theme in $THEMES; do
  i=$((i+1)); out=$RUN/gen/$CAT-$i.json; [ -s $out ] && continue
  while true; do
    nc -z localhost 15432 2>/dev/null || { nohup ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -L 15432:127.0.0.1:5432 trubbo-prod >> $RUN/tunnel.log 2>&1 & sleep 6; }
    (cd $API && $PY scripts/generate_pack.py --direct --dry-run --target-count 2 --language $LANG_ \
       --theme "$theme" --per-topic-cap 2 --no-judges --floor-fraction 0 --dedup-store pgvector --out $out) > $RUN/gen/$CAT-$i.log 2>&1
    rc=$?
    if grep -q -i -E "claude -p exited.*(session limit|hit your|limit reached|usage limit|quota|rate.?limit|429|529)" $RUN/gen/$CAT-$i.log; then
      rm -f $out; waits=$((waits+1))
      [ $waits -gt 24 ] && { echo "QUOTA $CAT-$i gave up" >> $RUN/run.log; exit 1; }
      echo "QUOTA $CAT-$i wait 30 min ($waits) $(date '+%H:%M')" >> $RUN/run.log; sleep 1800; continue
    fi
    echo "$CAT-$i rc=$rc $(grep -E '^questions:' $RUN/gen/$CAT-$i.log) $(date '+%H:%M')" >> $RUN/run.log; break
  done
done
echo "$CAT DONE" >> $RUN/run.log
