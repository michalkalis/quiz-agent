# Top-up with trend themes 2026-12-17: progress
Why: founder 12-17 ("začni generovať nové otázky, zisti aké nové témy by sa dali pridať, trending, doplň všetky jazyky,
generuj dokým bude týždenný limit, môžeš začať ukrajinčinou"). Weekly limit at start 69 %, resets 12-17 11:00.
Stock before: `stock-before.json` (uk thinnest: food 57, history 68, geography 84; en/sk/cs all above 100; fresh uk 0).
Trend research: `docs/research/question-theme-trends-2026-12-17.md`.

## Waves (themes-<wave>.json, gen/<wave>-<i>.json)
- `uk1` (uk, 147 core themes x 2, weighted to thin cells): `run.sh uk uk1 <first> <last>`, 4 streams.
- `tr1-<lang>` (uk, en, sk, cs; ~142 themes x 3): candidate NEW rotating categories extra-winter-sports, extra-football,
  extra-myths, extra-pokemon + trend batches in core categories (classic novels on screen, awards, Moon and space,
  K-pop, local hits of 2026). `run_n.sh <lang> tr1-<lang> <first> <last>`.
  The extra-* rows of tr1 are NOT imported until the founder decides whether the categories go live (server catalog
  `apps/quiz-agent/app/extra_categories.py`, names per language, window).

## Pipeline per wave
`run*.sh` (subscription, dry run) -> `review_wave.sh <wave> <lang>` (review.py per category: Opus pass 1, Sonnet web
check pass 2; then rate.py = blind difficulty; then merge.py -> approved-<wave>_<cat>.json) ->
`import.sh approved-<wave>_<cat>.json --dry-run|--execute` (prod, gates-v2, subscription fact-check + paid 10 % sample).
Live text for the duplicate check: `dump_live.sh` -> live/live-<lang>.txt (dumped 12-17 09:2x).
Resume: rerun the same commands; finished files are skipped.

## Status
- 09:18 uk1 started (4 streams); 09:22 tr1-uk started (4 streams); 09:24 tr1-en started (4 streams).
- 09:45 uk1 reviewed: 294 candidates -> 222 kept (dup_live 44). Blind rating: about a quarter easy, most medium.
- 09:50 import of uk1 started (`import_wave.sh uk1`), then queued tr1-en, tr1-uk, tr1-sk, tr1-cs (core files only).
  December paid fact-check cap (10 USD) is reached: Opus on the subscription approves, OpenAI spot checks are skipped.
- 09:55-10:07 tr1 reviewed and rated in all four languages. Kept per language (uk/en/sk/cs): winter sports 76/73/76/77,
  football 77/73/74/80, myths 79/81/84/82, pokemon 58/51/53/50; core batches about 50 per language.
- Fresh entertainment (`fresh/fresh.sh <lang> 15`, seeds by web-search subagents): sk inserted 14, all pending because
  the weekly job uses the paid fact-check (cap reached). Next: cs, uk, en; then re-gate the unchecked rows with
  `scripts/regate_unchecked_pending.py --factcheck subscription` (dry run first).
- `guard.sh` pauses import/review/fresh jobs at 88 % weekly usage and resumes them after the 11:00 reset.
- 10:07 decision page opened for the founder: which candidate categories go live, uk names for extra categories,
  2 USD more for spot checks, how much to generate in the new week. Extra-* files of tr1 wait for the answer.
- Known weak spot: the tr1-sk theme about the film Svina rests on a wrong research claim (the film is from 2020);
  check kept rows mentioning Svina before importing tr1-sk movies-music.
- 10:15 founder answered the decision page: all four candidate categories go live; extra categories also in uk;
  December spot-check cap 12 USD (import.sh); use the old week fully, then about 10 % of the new week.
  Catalog PR #1269 merged and deployed 10:3x (window 12-17 to 2027-02-28). `import_extras.sh <lang>` imports the
  extra-* files of tr1 and tr2, four languages in parallel.
- 10:16 wave `tr2-<lang>` (64 themes x 3, second round for the four new categories) and `uk2` (53 themes x 3, truly
  easy uk) started; guard and stream stop moved to 95 %.
- 10:31 uk extra categories are hidden in the App Store channel because approved rows are 32-50 per category (60 needed):
  wave `uk3` (79 themes x 5 from ../uk-extra-kids-2026-12-15/themes.json, "less obvious facts" rule) tops them up;
  `import_files.sh uk3`.
- Import approval rate so far (uk1): about 55 % approved, the rest pending (fact-check hold/fail, naturalness).

## Result (12-17 12:40, all imports done)
- Weekly usage: old week ended at 93 %; new week 8 % when the imports finished (founder: about 10 %).
- Core stock uk before -> after (approved, `stock-before.json` / `stock-after.json`): food 57 -> 88, history 68 -> 81,
  geography 84 -> 103, entertainment 89 -> 119, movies 92 -> 124, sports 92 -> 125, science 110 -> 142.
  en, sk, cs grew mainly in entertainment, movies-music and science (trend batches).
- New extra categories, approved rows en/cs/sk/uk (60 needed to show): winter sports 84/68/65/71, football 88/70/70/67,
  myths 97/73/75/69, pokemon 64/55/50/63. Live lists (`/categories/extra`): all four in en and uk, three (no pokemon)
  in sk and cs.
- uk existing extras after `uk3`: harry-potter 63 and video-games 70 are live; christmas 55, hunger-games 57, dune 54,
  techno 45, superheroes 35 still hidden.
- Fresh entertainment after the re-gate (68 unchecked rows -> 42 approved): en 24, sk 30, cs 30, uk 2 (alert stays;
  most uk fresh rows were held by the fact-check).
- Paid spot checks (cap 12 USD for December): about 40 run, 3 disagreements (rows held), spend about 0.6 USD.
- 12:45 round 3 (`round3.sh`): waves `uk4` (uk christmas, dune, hunger-games; 22 themes x 4) and `tr3-sk`, `tr3-cs`
  (pokemon; 14 and 10 themes x 3) for the cells just under 60; generation stops at 10 %, everything at 12 %.

## Open
- Pending rows (fact-check hold/fail, language check) stay beta-only; they could be repaired and re-gated later.
- Twin questions across languages were not checked in this run.
- uk1 entertainment, food and geography were imported before the cap was raised, so they had no paid spot check.
- uk superheroes and techno need another round to reach 60; uk fresh entertainment needs new seeds.
- 13:16 round 3 done, new week at 10 %, generation closed. Approved after it: pokemon sk 66, cs 67 (now live in all four
  languages); uk hunger-games 61 (live), uk christmas 59 and uk dune 55 (still hidden, one and five rows short).
  uk shows 7 extra categories, sk and cs 11.

## Fun of the questions (12-18 to 12-20)
- Founder 12-18 after playing: the new questions were not fun (random facts, hard to answer). Found: plain one-sentence
  form in 99 % of rows, about 15 % easy, narrow themes, "less obvious facts" rule in the top-up rounds. Founder: keep the
  questions plain, the facts themselves are the problem, most questions should be easy (about 50 %).
- Wave `fun1` (sk, 16 broad themes x 4, fact-choice rule in `themes-fun1.json`): 64 generated, 45 kept, 20 approved at
  import. Held: 14 language gate (mostly wording of the explanation), 6 fact-check confidence under 0.90, 5 real errors.
  Founder 12-20 on the 45: "otazky su fajnove". The rule is the confirmed pattern.
- `regate_lang.sh` + `fixes-fun1-language.json`: wording fixes for the 14 language-held rows, 8 more approved (28 of 45).
- December paid fact-check cap (12 USD) was reached on 12-18; paid spot checks are skipped until January.
- `judge.py` (independent Opus fun check against the confirmed rule) over the 1,527 approved rows of the 12-17 waves:
  good 654, ok 597, weak 276 (fans_only 121, record_trivia 81, too_hard 30, foreign_detail 23, obscure 19, dull 2).
- `fun_hold.py --execute`: 173 weak rows moved to pending_review (approval_revoked kind `fun_hold`, ids in
  `judge/held-ids.json`; undo by setting them back to approved). 103 weak rows stay approved because holding them would
  take an extra category under 60 in that language. Category lists unchanged (uk 7, sk 11, cs 11, en 11).
- Next: replace the remaining weak rows with questions made under the confirmed rule; build the rule into the generator.
