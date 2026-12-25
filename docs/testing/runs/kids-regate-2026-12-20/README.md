# Kids questions re-gate run 2026-12-20 (#236 — family section „S deťmi“, #238 — question QA gates)

Pending Slovak kids questions (pilots of 2026-12-04 and 2026-12-08, imported with a forced `pending_review`, no gates record)
went through gates-v2: Opus on the Claude subscription approves, no paid spot check (December cap used up).

## Command

From `apps/quiz-pack-api` (root `.env` sourced, prod DB through the `trubbo-prod` SSH tunnel on port 15432):

    LLM_GATEWAY=session NATURALNESS_CHECK=1 python scripts/regate_unchecked_pending.py --database-url "$DB" \
      --factcheck subscription --paid-sample 0 --include-ungated --ids-file ids.txt [--dry-run | --execute]

`ids.txt` = all 56 pending sk kids rows. Selected 54: the founder-handled row (fuj-04, „Môžeš kýchnuť s otvorenými
očami?“) and the row with an existing fact-check fail (dolphin, Minecraft) are not selected by the tool.

## Result

| | rows |
|---|---|
| selected | 54 |
| approved (`machine:gates-v2`) | 37 |
| held: language | 13 (4 for the explanation only, 1 answer + explanation, 6 answer/option grammar, 2 question wording) |
| held: fact check, confidence 0.85–0.88 below bar 0.90 | 3 |
| held: fact check fail (explanation claim, sea cucumber) | 1 |

Paid spend 0.00 USD (spot checks 0). Held rows keep their gates record; wording not fixed in this run.

## Slovak kids questions after the run

| band | topic | approved | pending |
|---|---|---|---|
| 4–6 | dinosaurs | 12 | 7 |
| 4–6 | gross-but-true | 12 | 6 |
| 7–9 | lego | 10 | 1 |
| 7–9 | minecraft | 9 | 3 |
| 10–12 | harry-potter | 10 | 1 |
| 10–12 | spies-and-codes | 8 | 1 |
| **total** | | **61** (before 24) | **19** (before 56) |

cs and en: no kids questions. uk: 128 pending, untouched.

A read-only gate pass over the same rows earlier the same day gave 39 passes; 4 rows flipped to held and 2 to pass
on the real run (model variance near the bars).
