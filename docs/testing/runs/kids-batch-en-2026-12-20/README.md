# English kids questions batch 2026-12-20 (imported)

#236 — family section „S deťmi“ (With kids). First English kids questions in production: 6 topics, written natively in
English, gated and imported. The family section stays switched off; nothing else changed (no code, prompt or app switch).

## Result

| band | topic | written | dropped before import | imported | approved | held (fact check) |
|---|---|---|---|---|---|---|
| 4–6 | dinosaurs | 35 | 1 | 34 | **30** | 4 |
| 4–6 | gross-but-true | 35 | 0 | 35 | **35** | 0 |
| 7–9 | lego | 35 | 1 | 34 | **33** | 1 |
| 7–9 | minecraft | 35 + 6 top-up | 1 | 40 | **31** (25 + 6) | 9 |
| 10–12 | harry-potter | 35 | 1 | 34 | **33** | 1 |
| 10–12 | spies-and-codes | 35 | 0 | 35 | **34** | 1 |
| **total** | | **216** | **4** | **212** | **196** | **16** |

- Held by type: language 0 (the language gate covers sk/cs only), fact check 16: 15 holds with confidence 0.70–0.88
  below the 0.90 bar (no claim contradicted), 1 fail (mc-13, the turtle home beach: read as a claim about real turtles).
  Held rows stay `pending_review` with their gates record (`held.json`); wording not fixed in this run.
- Dropped by the driver before import: dino-22 (contradicted dino-09, birds are dinosaurs), lego-29 and mc-22 (the
  importer's stem-leak guard: answer word in the question), hp-11 (Hagrid's giant parentage is a book-4 reveal, the
  no-spoiler rule). Edited: hp-04, hp-05 (stem leak: "giant" and "room" taken out of the question).
- Top-up: Minecraft had 25 approved, 5 short of 30; one round of 6 (5 + 15 %) written with "In Minecraft" in every
  question and plainly stated facts; all 6 approved. No other top-up.
- Paid spend 0.00 USD (paid sample 0, spot checks 0). Embeddings: 212 rows on OpenAI (fractions of a cent).
  Weekly subscription usage (all models): 25 % before, 29 % after.

## How it was made

Same route as the trial (`kids-trial-2026-12-20/`, founder-approved quality and go-ahead 2026-12-20):

- One Opus writer per topic on the Claude subscription, natively in English, each fact checked on a web page with the
  excerpt copied word for word. Writer brief = the generator's kids prompt (`prompts/question_generation_direct_kids.md`,
  unchanged) with its band section from `app.audience`, plus `brief.json`: the trial's rule carried over to English by
  `make_brief.py` (English and UK/US-neutral wording, British spelling where it must differ as the English corpus does;
  English Harry Potter names; 35 per topic; for 4–6 at most a third yes/no and nothing too obvious for a preschooler,
  from the trial feedback; no fan sites when an authoritative page exists).
- Shapes: 4–6 eight two-option, eight with three options, nineteen open; 7–9 and 10–12 nine multiple choice, 26 open.
- Duplicates: production had no English kids questions (`live-kids.json`, read-only dump of every kids row, any
  language); within a topic one writer kept the 35 apart by fact and `merge.py` refuses a repeated answer.
- `merge.py` validates every row with the shared `Question` model and the kids length caps
  (`app.kids_check.length_violation`), all within.
- Import through the established importer as a gated approval request (the kids pilots' route for hand-written rows,
  which carry no pipeline fact-check record): a row becomes `approved` (`machine:gates-v2`) only after gates-v2
  (source quality, whole-question fact check by Opus on the subscription). Imported band by band, dry run first each time.

## Commands

From this folder (root `.env` loaded by the scripts themselves, prod DB through the `trubbo-prod` SSH tunnel on 15432):

    ./dump_live.sh                                   # read-only: live-kids.json
    python make_brief.py && python prompt.py <category> [n]
    CATS=<cat,cat> python merge.py                   # gen/*.json -> questions.json (all six without CATS)
    ./import.sh --dry-run && ./import.sh --execute
    ./counts.sh                                      # read-only: en kids counts and the held rows' records

`import.sh` runs `scripts/import_questions_json.py --json-path questions.json --review-status approved
--factcheck subscription --paid-sample 0` with `LLM_GATEWAY=session`. The top-up prompt
(`writer-prompt-family-minecraft-topup.txt`) was rendered with the 34 written Minecraft questions as the avoid list
(`avoid-family-minecraft-topup.json`, read by `prompt.py` under the name `avoid-family-minecraft.json`).

## Files

`brief.json` · `writer-prompt-<category>.txt` · `gen/<category>.json` (writers; `family-minecraft-topup.json`) ·
`questions.json` (the 212 imported rows) · `held.json` (the 16 pending rows with their gates record) · `live-kids.json`.
