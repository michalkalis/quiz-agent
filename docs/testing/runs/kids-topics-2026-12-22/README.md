# Kids ("S deťmi") topics 2026-12-22

Why: founder 12-22: more questions from further topics, categories and languages, while the subscription has room. The kids
catalog (`apps/quiz-agent/app/family/topics.py`) has 24 band + topic cells, only 6 had questions. A topic shows in the app only
with a whole round of approved questions in that language (6 for 4-6, 10 for the older bands).

## Method
1. `write.py` (Opus 5.6): one writer per cell finds the facts once, in English; each language then gets its own natural
   wording, not a translation. `topics.py`: 16 shared cells, 2 native ones (fairy tales, sounds and funny words: own content per
   language), 6 cells only for Ukrainian (`write_uk.py`, adapts the live English facts).
2. `judge_cells.py` (Opus 5.5, independent): good / ok / weak, checks the age, the fact and a second possible answer. Only "good" goes on.
3. `merge.py`: also drops answers already live in the topic and rows in `judge/driver-drop.json` (read by the driver).
4. `import.sh` / `import_split.sh`: gates-v2 with the fact-check on the subscription, paid sample 0; what does not pass stays
   pending_review (beta only).

`ROUND=b` = second round with new facts, so a topic has more than one game.
`dump_kids.py` counts approved/pending per band, topic and language; `show.py <file>` prints a file for reading.

## Result (12-23, 00:53)
- Inserted 2189, approved 1953 (en 511/543, sk 454/520, cs 460/520, uk 528/606); the other 236 are pending_review (beta only).
  Difficulty of the approved: easy 810, medium 1143. Plus 69 older pending Ukrainian rows approved by `regate.sh` (76 checked).
- All 24 band + topic cells are live in all four languages (before: 6 in sk/cs/en, a few in uk). Smallest cell 15 approved rows
  (cs Roblox 10-12), counts in `counts-after.txt`. `ROUND=c` = Roblox only, it was one row short in Czech.
- Paid spend 0 apart from the embeddings. Weekly subscription usage 48 % -> 62 % for this and the fun6/fun7 waves together.

## Notes
- About 40 % of the written rows were judged "ok" (fine but plain) and left out; they stay only in the local `gen/`.
- Repeats between ages are intended (7-9 and 10-12 share some football and space facts); within one topic and age the writer got
  the earlier questions as an avoid list.
- Import speed: the fact-check runs row by row, about 10 s each; `import_split.sh` (three parts per language) took 25 minutes
  for what one process per language did in an hour.
