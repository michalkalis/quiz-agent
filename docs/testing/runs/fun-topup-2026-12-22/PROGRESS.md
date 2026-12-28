# Fun question top-up 2026-12-22

Why: founder 12-22: new questions for the new App Store versions, this time fun ones, start with what is missing most;
everything on the Claude subscription. Fact rule = the one confirmed on wave `fun1` (2026-12-20).

## How the gap was measured
`dump_stock.py` (what an App Store player can get, approved translations included) -> `judge_all.sh` (independent Opus 5.5 fun
verdict good / ok / weak, same prompt as 12-18) -> `matrix.py`. Before: `matrix-before.txt`, after: `matrix-after.txt`.
Calibration: 20 of 24 live questions of the wave the founder liked were "good", none "weak".
Thinnest in fun questions: sports (sk 31, cs 30), English geography (41), then movies-music and food in sk and cs.
Untranslated English rows also reach sk/cs players (translated while playing) and are not in the sk/cs numbers.

## Waves (`themes-<wave>.json`, `run_n.sh <lang> <wave>`)
- `fun2-<lang>`: thinnest core cells, confirmed rule plus the list of answers already used. Only 13 to 19 % rated easy in sk and uk.
- `fun4-<lang>`: easy wave (`make_themes_easy.py`): ask for a well-known answer, let the clue be playful. 67 to 88 % rated easy.
- `fun3-uk`, `fun5-uk`: Ukrainian extra categories that were hidden under 60 rows.

## Pipeline per wave
`run_n.sh` -> `review_wave.sh` (fun gate: only "good" goes on -> review.py pass 1 and web check -> blind difficulty -> merge) ->
`twins.py` (same fact across categories and languages; for sk/cs also against English) -> read by the driver -> `import_wave.sh`
(gates-v2, fact-check on the subscription, paid sample 0).

## Result
- Inserted 557, approved 509 (en 161/168, sk 101/110, cs 92/101, uk 155/178); 91 % approved, 12-17 waves were about 55 %.
  The other 48 are pending_review (beta only). Difficulty of the 557: easy 262, medium 250, hard 45.
- uk extra categories superheroes 66, dune 62, christmas 61 are live; techno 66 shows from its window start 12-23.
- Paid spend 0 apart from the embeddings (fractions of a cent). Weekly subscription usage 36 % -> 44%.
- PR #1305: the fact rule is also in the weekly fresh-entertainment job (merged; deployed 12-22).

## Notes
- Writer model: the session gateway calls the alias `opus`, which resolved to claude-opus-5-6 when checked at 09:50, while
  provenance says claude-opus-5-5. Judge, pass 1 and the difficulty rating are pinned to claude-opus-5-5.
- Session 8c returned repaired older questions the same morning (repair-pulled-238); those back by 09:55 are judged here too.

## Weak older rows archived (founder, 2026-12-22, page 49)
- Decision: out of the App Store version and the beta, kept archived so they can be re-rated or repaired later.
- `fun_archive.py --execute`: 375 rows approved -> archived (en 150, sk 72, cs 52, uk 101), ids and reasons in
  `judge/archived-ids.json`, `approval_revoked.kind = fun_archive`; `--undo` restores them. Smallest core category after: 79 (cs science).
- From the founder's comments: reality shows are fun and not niche, so 3 listed rows stay (SuperStar winner, Farma, SuperStar jury);
  the ski "pizza" question (sk, plus its cs twin) went out; a real case with a political background (Kuciak) is not a quiz topic.
- The 173 rows held on 12-18 (`fun_hold`) are still pending_review (beta).

## Second request, evening 12-22: more topics and languages (`fun6`, `fun7`)
- Founder: treat the comments from page 49 as general lessons (natural sentence, no slang or saying ordinary adults do not know,
  reality shows are fine, no real crimes or political affairs even through a film). They are in the writer, judge and review prompts
  here and in the weekly job (PR #1312, deployed 12-22).
- `fun6-<lang>`: thinnest core categories per language. Inserted 511, approved 469.
- `fun7-<lang>`: extra categories football, winter sports, Pokémon, myths, all four languages. Inserted 160, approved 141
  (en 44/45, sk 29/34, cs 33/39, uk 35/42).
- Fun core rows after (`matrix-after2.txt`): smallest category en 110 (was 87), sk 87 (was 65), cs 89 (was 61), uk 96 (was 75).
- Writer claude-opus-5-6, judge and review claude-opus-5-5, all on the subscription.
- Kids topics of the same evening: `../kids-topics-2026-12-22/README.md`.
- 33 weak rows remain in the sk/cs view: 30 are translations judged weak only for sk/cs players (their English row is fine for
  English players, archiving it would take it from everybody), 3 are own rows kept or judged after the archive (reality shows).

## Open
- Easy fun rows are still few in en history (27), cs science (29), cs sports (30), sk sports (31).
