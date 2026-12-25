# Czech kids questions batch 2026-12-20 (imported)

#236 — family section „S deťmi“. Czech kids questions for all six topics, after the founder approved the Slovak trial
(`../kids-trial-2026-12-20/`, „Áno, pokračuj veľkou dávkou“; be frugal with the subscription). Before this run production
had no Czech kids questions. **Now every topic has at least 30 approved.** The section stays off; no app switch changed.

## Result

| band | topic | written | imported | approved | held: language | held: fact check |
|---|---|---|---|---|---|---|
| 4–6 | dinosaurs | 35 + 3 | 38 | **30** | 3 | 5 (hold) |
| 4–6 | gross-but-true | 35 | 35 | **31** | 0 | 4 (hold) |
| 7–9 | lego | 35 + 3 | 38 | **30** | 4 | 3 hold + 1 fail |
| 7–9 | minecraft | 35 + 3 | 38 | **31** | 2 | 4 hold + 1 fail |
| 10–12 | harry-potter | 35 + 4 | 37 | **30** | 6 | 1 (hold) |
| 10–12 | spies-and-codes | 35 | 34 | **32** | 0 | 2 (hold) |
| | **total** | **223** | **220** | **184** | **15** | **21** |

"+ n" = the top-up round t1 (missing count +15 %) for the topics below 30 after the first round. Gross-but-true and spies did
not need one. Held rows stay `pending_review` (beta only) with their gates record.

- Held, language (15): the explanation wording 9, the question wording 7 (one row had both). Examples: „ne větší než pes“,
  „projedou autoškolu“, „rarachové, které“.
- Held, fact check (21): 19 `hold` at confidence 0.70–0.88, below the 0.90 bar, mostly where the source hedges (Spinosaurus
  sail, Microraptor colour, dolphin to treasure). 2 `fail`: lego-cs-04 (raw plastic is granulate, so the option „sypký jako
  písek“ is also right) and minecraft-cs-17 (the panda that sneezes is a baby panda, not a red panda).
- Explanation repair: 1 tried, 1 repaired and approved (spies-and-codes-cs-10).
- Not imported (3): harry-potter-cs-28 (it says astronomy is the only Hogwarts subject with a real-world match; the writer
  called it disputable) and harry-potter-cs-14 and spies-and-codes-cs-04, which the importer's guard flagged as stem leaks
  that no rewording could fix within the answer length cap.
- Reworded before import, for the guard's stem-leak flag (answer word in the question): minecraft-cs-02, -21, -32, harry-potter-cs-04, -31.
- Paid spend **0.00 USD**: fact check on the Claude subscription, paid sample 0, spot checks 0. Embeddings on OpenAI (fractions of a cent).
- Weekly subscription usage (all models): 25 % before, 30 % after.

## Czech kids questions in production after the run

| topic | approved | pending |
|---|---|---|
| family-dinosaurs | 30 | 8 |
| family-gross-but-true | 31 | 4 |
| family-lego | 30 | 8 |
| family-minecraft | 31 | 7 |
| family-harry-potter | 30 | 7 |
| family-spies-and-codes | 32 | 2 |

## How it was made

Same route as the trial: Opus writers on the Claude subscription, one writer per topic (top-up: one per band), writing natively
in Czech and copying each excerpt word for word from a fetched page. Brief = the generator's kids prompt
(`prompts/question_generation_direct_kids.md`, unchanged) with its band section, plus `brief.json`: the trial's rule adapted
to Czech (the case example in Czech, Czech Harry Potter names after Medek, Czech Minecraft and LEGO terms), 35 per topic,
multiple choice about 25 %, and for 4–6 at most a third two-option rows and nothing too obvious (trial feedback). The
facts may repeat the Slovak set. Duplicates: the writers worked against an avoid list. For round 1 that was the empty Czech
production set; for t1 it was every row of this batch (`live-cs-kids.json`, the read-only dump before t1). No two rows in
the batch share a fact or a correct answer. Kids length caps (`app.kids_check.length_violation`) were checked in
`merge.py`: 0 over.

Import through the established importer with gates-v2. `--review-status approved` is the approval request route used for
writer rows, which have no pipeline fact-check record. It approves nothing by itself: every row goes through source quality,
the cs language gate and the whole-question fact check, and only passes become `approved` (`reviewed_by=machine:gates-v2`).

    # from apps/quiz-pack-api, root .env sourced, prod DB through the trubbo-prod SSH tunnel (port 15432)
    LLM_GATEWAY=session NATURALNESS_CHECK=1 python scripts/import_questions_json.py --factcheck subscription \
      --paid-sample 0 --review-status approved --json-path <file> --database-url "$DB" --dry-run | --execute

Files imported in order: `questions-46.json` (70), `questions-79.json` (70), `questions-1012.json` (67), `questions-t1.json` (13).

## Files

`brief.json` · `prompt.py <category> [n round]` → `writer-prompt-*.txt` · `gen/*.json` (writers) · `merge.py [round]` →
`questions.json` (all 210 written in round 1) / `questions-t1.json` · `import.sh <file> --dry-run|--execute` ·
`dump_live.sh` / `dump_live.py` → `live-cs-kids.json` (read-only) · `status.py` (read-only, run through dump_live's
environment) → `status.json` (per row: status, gate reasons, findings).

## Samples (approved)

| band | question | answer |
|---|---|---|
| 4–6 | Jak vypadají bobky vombata? | Jako kostky |
| 4–6 | Vejce maiasaury byla velká asi jako vejce kterého ptáka? | Pštrosa |
| 7–9 | Co dáš navrch na dva bloky sněhu, aby ožil sněhulák? | Dýni |
| 7–9 | Jaké písmeno připomíná ruka minifigurky? | C |
| 10–12 | Čím se dá uspat Hagridův trojhlavý pes Chloupek? | Hudbou |
| 10–12 | Proč je nápis vepředu na sanitce napsaný zrcadlově obráceně? | Aby se dal číst v zrcátku |

Weakest approved, for a look: dinosaurs-cs-35 („K čemu měl Parasaurolophus dlouhý hřeben?“ → „K troubení“: scientists'
guess stated as fact), lego-cs-35 (8 studs on a 2×4 brick: the writer's arithmetic, not stated in the source),
lego-cs-07 (a tower over 3 km before the bottom brick breaks: a calculation, and a number a child cannot picture).
