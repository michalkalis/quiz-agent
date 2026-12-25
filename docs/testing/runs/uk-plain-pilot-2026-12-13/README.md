# #261 plain-stem pilot — 30 Ukrainian questions (2026-12-13)

Dry run of `GEN_PLAIN_STEM=1` (#261 — plain, direct questions). Nothing imported into any database.

## How it was run

- `run.sh`: same settings as `../uk-corpus-2026-11-19/run.sh` (Opus 5.5 generation, critique and verify; uk house style v2; naturalness and answerability checks; `--direct --dry-run --dedup-store noop --no-judges --floor-fraction 0`), plus `GEN_PLAIN_STEM=1`. One job at a time, cwd `apps/quiz-pack-api`.
- Subscription only: `claude auth status` showed `authMethod: claude.ai`, `LLM_GATEWAY=session`. The paid keys from `.env` were blanked after sourcing (an invalid OpenAI key, no Anthropic or OpenRouter key), so a paid call would have failed loudly. None did.
- `themes.json`: 15 themes x 2. Geography 4, food 4, entertainment 3, then film and music, sport, science and history 1 each. 4 themes ran with `--mcq-bias`.
- `merge.py`: one self-review pass (plain wording, one answer, natural Ukrainian, fact matches the source), then `merged-uk.json` and `dropped.json`.
- Subscription use: weekly limit 19 % before, 20 % after. This session also counts toward it.

## Counts

| | |
|---|---|
| Candidates generated | 31 (one in-pack duplicate dropped, refilled by top-up) |
| Rejected by the plain-stem guard | 0 (the prompt rule alone kept every stem under the cap) |
| Produced | 30 |
| Dropped in review | 2: a croissant fact asked twice; a Mercury-or-Venus comparison that answers itself |
| Fixed in review | 4: two wordings (vanilla, Lomachenko), three sources moved to en.wikipedia.org (one of them is the vanilla fix); plus one spelling in an explanation («в'єнуазрі») |
| Kept | 28, 6 of them multiple choice (21 %) |

## Question length (words in the question; `craft_guards.stem_word_count`)

| | n | median | p90 | max | 2+ sentences |
|---|---|---|---|---|---|
| Pilot, kept | 28 | 9 | 12 | 13 | 0 % |
| uk corpus 2026-11-19 | 196 | 24 | 31 | 36 | 98 % |

## Observation for the founder

With the story removed from the question, a few questions are plain recall ("Який гурт записав «Smells Like Teen Spirit»?"). The interesting part moved into the explanation, as intended. Whether that still feels fun is for the blind round to decide.
