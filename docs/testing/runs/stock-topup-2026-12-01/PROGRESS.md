# Stock check + top-up 2026-12-01 — progress

Stock before: `stock-before.json` (admin endpoint `/api/v1/admin/question-stock`, same as the daily #199 check).
Below 50: en sports 41, en food-everyday 47 (uk cells/fresh also low: uk generation excluded by founder decision).
Healthy: fresh entertainment en 39 / sk 44 / cs 52 (min 15); daily challenge ~160+ days per language, timely slot 20–35 days;
extra categories 61–79 per key and language (min 60); Christmas 22–27 and New Year 10–11 per language.

Plan: en only, 24 themes x 2 per category (`themes.json`) -> `run.sh <cat>` (subscription, dry run, pgvector dedup vs prod)
-> independent reviewer per category -> `review-<cat>.json` -> `merge.py sports food-everyday` -> `run_import.sh --dry-run|--execute` (review status auto).
Resume: rerun `run.sh <cat>` (skips finished gen files).

## Status
- 20:50 generation started (sports), 20:55 food-everyday started.
- 21:23 generation done: 48 themes, sports 45 questions (pipeline drops: dedup 5, answerability 4, craft 4), food-everyday 35 (dedup 13, answerability 6, craft stem_leak 7). Every row has source_url.
- sports review (sonnet, review-sports.json): keep 41 (3 stay in classifier category), drop 4 (dup_live 2, dup_set 1, may_change 1), fixes 4 (one Air Race tense fix added by lead).
- food-everyday review running.
- food-everyday review (sonnet): keep 33 -> 32 after lead dropped a same-answer chopsticks cliché; drops dup_set 1, not_voice 1, craft 1; fixes 5.
- 21:27 merged 73 rows (tag stock-topup-2026-12), imported with review status auto: 71 machine-approved, 2 pending_review (long_explanation). Verified in DB.
- Stock after (`stock-after.json`): en sports 41 -> 80, en food-everyday 47 -> 76; no en/sk/cs alerts left (uk alerts remain, uk excluded). DONE.
