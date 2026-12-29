# #261 — 500 plain, direct Ukrainian questions (2026-12-13)

Dry run of #261 (plain, direct questions) at full batch size. The result is `merged-uk.json`, 505 native Ukrainian questions. The batch run itself wrote nothing to a database. **Imported to production afterwards, on 2026-12-13 and 14** (status 2026-12-29: 266 approved, 155 pending_review, 84 archived).

## How it was run

- `run.sh 2 298`: 298 themes x 2 questions, one job at a time, cwd `apps/quiz-pack-api`. Settings are the same as `../uk-plain-pilot-2026-12-13/run.sh`: Opus 5.5 generation, critique and verify; uk house style v2; naturalness and answerability checks; `GEN_PLAIN_STEM=1` (on by default since PR #1217); `--direct --dry-run --dedup-store noop --no-judges --floor-fraction 0`. On top of that, each theme sets a forced category, a difficulty sentence in the prompt, and `--mcq-bias` on 100 of the 298 themes.
- Subscription only: `LLM_GATEWAY=session`. The paid keys from `.env` are blanked after sourcing, so any paid call would have stopped the run with an error in the log. None did. The run checked weekly usage every 50 themes and would have stopped at 80 %.
- `themes.json`: 298 themes, weighted toward the thinnest approved uk categories: geography 51, food 42, entertainment 41, sports 36, science 35, film and music 35, history 29. The other 29 themes are mixed general knowledge with no forced category. The old `general` id no longer exists, so the model placed those questions in the categories below.
- Review: six fresh-context Opus editors, one per 50 themes (`review/slice-N.txt` → `review/review-N.json`), following `review/editor-brief.md`. After slice 1, the source rule was tightened: open the source for at least half of the rows and for every row in doubt, and check the explanation against the source as well.
- `review/dups.json`: one duplicate pass of every row the editors did not drop, against the 410 uk questions already generated (`review/known.txt`: batches 2026-11-18 and 2026-11-19 plus the pilot) and within the batch.
- `review/review-trim.json`: a fresh Opus editor picked the 22 weakest multiple-choice rows (guessable, plain recall, awkward to read aloud), which brought multiple choice down to 30 %. Two over-long options were shortened by hand to the 40-character cap.
- Source-check pass (`review/verify-brief.md`, `review/verify-slice-N.txt` → `review/review-verify-N.json`): five more fresh-context Opus editors opened the source for every kept row not yet checked and checked the question, answers, options and every claim in the explanation against it. See "Source-check pass" below.
- `merge.py prep` / `merge.py merge` → `merged-uk.json`, `dropped.json` (id8 → reason), `review/source-check.json` (per kept row: `source_opened` and which review pass opened it). Rows that hit a topic-policy keyword are kept ("hold" tier, see "Known weak spots"); every other mechanical check must pass.

## Counts

| | |
|---|---|
| Produced | 590 (6 themes yielded 1 question instead of 2) |
| Dropped by editors | 31: 23 near-duplicates within a slice, 8 policy (death, burial, violence, a theft, an execution) |
| Dropped as duplicates | 32: 25 repeat a known uk question, 7 repeat another new row |
| Dropped to trim multiple choice | 22 |
| Fixed | 249 of the kept rows (wording, sources, alternatives, explanations, facts): 185 in the first review, 64 more in the source-check pass |
| **Kept** | **505** |

Per slice (editors):

| Slice | Rows | Keep | Fix | Drop | Sources opened | Factual errors |
|---|---|---|---|---|---|---|
| 1 (themes 1–50) | 100 | 61 | 31 | 8 | 47 | 5 |
| 2 (51–100) | 100 | 74 | 20 | 6 | 68 | 6 |
| 3 (101–150) | 99 | 62 | 31 | 6 | 57 | 11 |
| 4 (151–200) | 97 | 53 | 41 | 3 | 80 | 11 |
| 5 (201–250) | 100 | 60 | 36 | 4 | 53 | 12 |
| 6 (251–298) | 94 | 48 | 42 | 4 | 67 | 10 |
| **Total** | **590** | 358 | 201 | 31 | **372** | **55** |

The editors opened sources for 372 of 590 rows (63 %) and found 55 factual errors (15 % of the rows they checked). Every error was fixed or the row was dropped. Most errors sat in the explanation, not in the question or answer: numbers, dates and shares slightly off, and popular myths or anecdotes stated as fact.

## Source-check pass

After the first review, 178 kept rows had never had their source opened. Slice 1 also ran before the rule to check the explanation against the source, so its 42 kept rows with an opened source were checked again. That makes 220 rows, in five slices of 44, each read by a fresh-context Opus editor (at most three at a time). Every editor opened the source for all 44 of its rows. Where the source did not support a fact, the editor found a better one (Wikipedia first, no Russian sources) and opened it.

| | |
|---|---|
| Rows checked | 220 (all sources opened) |
| Kept as they were | 145 |
| Fixed | 75 (28 with a replaced source) |
| Dropped | 0 |
| Factual errors | 27 (12 %): 21 only in the explanation, 6 in the question, an accepted answer or an option |

Examples: two accepted answers for jackfruit named breadfruit, a different fruit (removed). A wasabi multiple-choice distractor, mustard, was partly correct (replaced). Blackbeard's lit fuses were under his hat, not in his beard (question fixed). The 1968 demo mouse had three buttons, not one (explanation fixed).

**Result: all 505 kept rows (100 %) have had their source opened and checked by an editor** (`review/source-check.json`). Across both passes, 82 factual errors were found and fixed.

## Kept rows

| Category | Kept |
|---|---|
| geography-world | 91 |
| entertainment | 79 |
| history | 72 |
| food-everyday | 68 |
| science-nature | 68 |
| movies-music | 65 |
| sports | 62 |

- Difficulty: easy 159, medium 254, hard 92.
- Multiple choice: 151 of 505 (30 %). Before the trim it was 204 of 590 produced (35 %), and 173 of 527 after editor drops and duplicates (33 %).
- Words in the question (`craft_guards.stem_word_count`): median 9, p90 12, max 15. Every question is within the 18-word cap.
- Context form (short context + question): 3 of 505 (1 %), against the target of about 1 in 5. The generator almost never chooses the context form on its own. As instructed, nothing was regenerated just for this.
- Sources: every row has one; 426 point to Wikipedia.

## Subscription use

Weekly limit (all models): 21 % at the start of the run, 31 % when generation ended, 32 % after the review and merge, 33 % → 34 % across the source-check pass. Other sessions on this machine counted toward it in the same period.

## Known weak spots

- Every kept row has been checked against its source once. A single editor can still miss a detail: the second look at the 42 slice-1 rows that had already been checked still found 7 errors, 5 of them in explanations, which the first slice-1 editor was not yet asked to check. The importer's fact-check is the next filter.
- 20 kept rows hit a topic-policy keyword ("hold" tier: "президент", historical "війна", "фронт" in a weather sense, "Верховна Рада" in the 1991 referendum…). The editors judged each topic as fine. The importer still holds them as `pending_review` (TestFlight only) because `machine_approval._uk_reason` recomputes the policy check.
- Duplicate calls: two "known" duplicates are judgement calls and were dropped (storks wintering in Africa, the feather-grass seed). The multiple-choice trim also caught 3 near-duplicates that the duplicate pass missed, so a few more topic overlaps may remain.
- Plain recall: some plain questions are now pure recall ("Якої національності детектив Еркюль Пуаро?"). The interesting part moved into the explanation, as #261 intended.
- Ukrainian Writing and Language Day moved from 9 November to 27 October in 2023. The one row that had the old date was fixed. No other row in this batch states the old date. The merged files of earlier runs (`../*/merged-*.json`, all languages) have no row that gives this day the old date.
- No native Ukrainian speaker has read the rows. Naturalness rests on the generation-time check plus the eleven editors (six in the first review, five in the source-check pass).

## Import

`run_import.sh` imports `merged-uk.json` into production through an SSH tunnel. It runs as a dry run by default. All 505 rows are in production since 2026-12-14. With `--execute`, rows that pass every uk gate and the fact-check become approved, and the rest stay `pending_review`.
