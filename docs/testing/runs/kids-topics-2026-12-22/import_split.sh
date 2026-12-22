#!/usr/bin/env zsh
# Import questions<round>-<lang>.json in three parts per language side by side (whole topics stay together).
# Usage: import_split.sh <round> <lang>...   Logs: logs/import<round>-<lang>-<part>.log, end marker in logs/imports.log
RUN=${0:A:h}; cd $RUN; R=$1; shift; mkdir -p gen/parts
for l in $@; do
  python3 - $R $l <<'P'
import json, sys
r, l = sys.argv[1:]
rows = json.load(open(f'questions{r}-{l}.json')); cells = sorted({q['tags'][2].rsplit('-', 1)[0] for q in rows})
for p in range(3):
    part = [q for q in rows if cells.index(q['tags'][2].rsplit('-', 1)[0]) % 3 == p]
    json.dump(part, open(f'gen/parts/{r}-{l}-{p}.json', 'w'), ensure_ascii=False)
P
  for p in 0 1 2; do ./import.sh gen/parts/$R-$l-$p.json --execute > logs/import$R-$l-$p.log 2>&1 & done
done; wait; echo "SPLIT DONE $R $* $(date '+%H:%M')" >> logs/imports.log
