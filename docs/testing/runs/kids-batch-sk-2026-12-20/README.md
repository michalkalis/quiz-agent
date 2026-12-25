# Slovak kids questions batch 2026-12-20 (imported)

#236 — family section „S deťmi“. The founder approved the trial (`kids-trial-2026-12-20`) and the big batch
(„Áno, pokračuj veľkou dávkou“, frugal with the subscription). Goal: at least 30 approved Slovak questions per topic.
**Reached in all six topics.** Paid spend 0.00 USD (no paid fact-check, spot checks 0); embeddings only (fractions of a cent).
Weekly subscription usage (all models): 25 % before, 29 % after.

## Production sk kids questions after the run

| band | topic | approved before | approved after | pending after |
|---|---|---|---|---|
| 4–6 | dinosaurs | 12 | **31** | 11 (7 old + 4 new) |
| 4–6 | gross-but-true | 12 | **31** | 13 (6 old + 1 trial + 6 new) |
| 7–9 | lego | 10 | **32** | 2 (1 old + 1 new) |
| 7–9 | minecraft | 9 | **30** | 7 (3 old + 1 trial + 3 new) |
| 10–12 | harry-potter | 10 | **31** | 4 (1 old + 2 trial + 1 new) |
| 10–12 | spies-and-codes | 8 | **31** | 2 (1 old + 1 new) |
| | **total** | **61** | **186** | 39 (the 19 older pending rows untouched) |

## Step 1: trial import (`trial-import.json`, built by `fix_trial.py`)

36 trial questions − 3 dropped (founder: weaker) = **33 imported, 29 approved, 4 held**.
- Dropped: spy-04 hollow coin with microfilm, hp-03 the sport modelled on metlobal, dino-05 tyranosaurus on two legs.
- Fixed before import (the trial gates' findings): gross-06 question („aby ho mohla vysať“), lego-02 / spy-02 / mc-02
  explanations (unnatural phrase / the unsupported "even on the player's shoulder" removed).
- hp-06: open.edu answers 403 and the gate's proposal was a fan site; moved to Wikipedia „Hogwarts“ (infobox: motto and
  translation „Never tickle a sleeping dragon.“); „v erbe“ removed from the question since that page does not say crest.
- Held: gross-04, hp-04 (fact-check below the bar; both passed in the trial, model variance), mc-01 („aby sa skrotil“),
  hp-06 (explanation grammar „nikdy nešteklí“).

## Step 2: new questions

Written per topic = ceil((30 − approved after step 1) × 1.15); one top-up round only for 4–6 (×1.5 for the pass rate
seen in the main round). Two new rows were dropped before import because they repeat trial facts the founder dropped
(hp-b09 real-life metlobal, spy-b10 hollow coin); mc-b19's answer was narrowed to the source („Tam, kde sa objavila“),
dino-t02 reworded to one dinosaur (source names one).

| topic | written | imported | approved | held |
|---|---|---|---|---|
| dinosaurs | 15 + 3 top-up | 18 | 14 | 4 |
| gross-but-true | 15 + 5 top-up | 20 | 14 | 6 |
| lego | 17 | 17 | 16 | 1 |
| minecraft | 19 | 19 | 16 | 3 |
| harry-potter | 20 | 19 | 18 | 1 |
| spies-and-codes | 20 | 19 | 18 | 1 |
| **total** | 114 | 112 | 96 | 16 |

Held reasons (rows stay `pending_review`, wording not fixed in this run):
- language (7): gross-b08, gross-b10, gross-b14 (phrases with „cikanie“ / „kakanie“), gross-b13, dino-b09 (explanation),
  mc-b04 („Aký krompáč potrebuješ aspoň“), mc-b13 („Akú sladkosť okrem bambusu“).
- fact-check hold, confidence below the bar (7): dino-b01, dino-b07, dino-b08, gross-b09, gross-t01, lego-b05, spy-b08.
- fact-check fail (2): mc-b07 (the question does not say it is about Minecraft), hp-b06 (Hufflepuff dormitories
  "under the kitchen" contradicted).

## Route (same as the trial and `kids-regate-2026-12-20`)

- Writers: one Opus subagent per topic on the Claude subscription, native Slovak, every fact opened on a page and the
  excerpt copied word for word. Brief = `prompt.py <category> [counts-topup.json]` → `writer-prompt-*.txt`: the
  generator's kids prompt (unchanged) + the trial's `brief.json` rule + the trial feedback (≤ ⅓ yes/no for 4–6, Slovak
  case of answers and options, one-sentence explanation within the source, multiple choice 20–30 %, no spoilers,
  „ťuknúť“) + avoid list = every sk kids row in prod (`live-sk-kids.json`, any status, refreshed after each import).
- `merge.py <category>...` → `questions-*.json` (Question model, kids length caps; fails loud).
- `import.sh <file> --dry-run`, then `--execute`: `import_questions_json.py --factcheck subscription --paid-sample 0`,
  `LLM_GATEWAY=session`, `NATURALNESS_CHECK=1`. Hand-written rows have no pipeline fact-check record, so the importer
  inserts them `pending_review` (`verified=None`) without calling a gate.
- `regate.sh ids-*.txt --dry-run`, then `--execute`: `regate_unchecked_pending.py --include-ungated --factcheck
  subscription --paid-sample 0` on exactly the imported ids; gates-v2 (source quality, sk language gate, whole-question
  fact-check, Opus on the subscription) runs once per row and approves a pass (`machine:gates-v2`).
- `dump_live.sh` (read-only transaction) for the avoid list and the counts above. No code, prompt or app switch changed.

## Weakest approved new ones

dino-b10 „Na čo sa podobal dlhý chvost diplodoka?“ → „Na bič“ (a preschooler may not think of a whip) ·
spy-b17 Voynich manuscript → „Rastliny“ (the excerpt covers only its herbal section) ·
lego-b14 Ninjago teacher → „Sensei Wu“ (Slovak dub name unverified; „Majster Wu“ accepted too).
