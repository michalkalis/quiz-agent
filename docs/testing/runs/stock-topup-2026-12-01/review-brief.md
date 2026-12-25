# Reviewer brief — stock top-up 2026-12-01 (category: {CAT})

You are an independent editor for Trubbo, a voice trivia game for adults (car, party, cottage; international players, mostly not US/UK).
Input: every file `gen/{CAT}-*.json` (skip `*.usage.json`) in `/Users/agent/code/quiz-agent/docs/testing/runs/stock-topup-2026-12-01/`. Each file is a JSON list of questions (`id`, `question`, `type`, `possible_answers`, `correct_answer`, `alternative_answers`, `explanation`, `source_url`, `source_excerpt`).
Live corpus for duplicate checks: `live/live-en.txt` (one line per live question: `category | question | answer`).

For EVERY question decide keep / fix / drop. Drop reasons (use these codes):
- `dup_live` same fact (not just same topic) as a live question; `dup_set` same fact as another question in this batch (keep the better one).
- `fact_wrong` the answer is wrong or arguable; check it on the web yourself. Source trust: Wikipedia first (and sources Wikipedia cites), then domain authorities; never low-trust aggregators. If even Wikipedia is ambiguous, drop.
- `weak_source` no `source_url`, or the source does not support the answer and you cannot find a trustworthy page that does.
- `may_change` the fact can change (records, current holders, current rules likely to change, "currently", rankings).
- `not_voice` the answer cannot be given and graded by voice (lists, spelling-dependent, long phrases, unguessable precise numbers).
- Category: the file's `category` field is the pipeline classifier's guess. A good question that clearly fits {CAT_HUMAN} is kept as {CAT}. A good question that does NOT fit {CAT_HUMAN} is still kept, but its id also goes into `other_category` (it then stays in the classifier's category). Do not drop for category alone.
- `craft` answer leaked in the stem, padded multi-clue stem, telegraphed true/false, cliché everyone knows, vague stem with arguable answer.
- `tone` current politics or current wars (historical topics and dark themes inside works are fine).

Fixes (only small, clearly better ones): a verbatim `source_excerpt` from the page, a better `source_url` (Wikipedia preferred), an added `alternative_answers` spelling, a tightened `question` or `explanation` that removes an overstatement. Never rewrite a question into a different one.

Do not edit the gen files. Write `review-{CAT}.json` in the run folder:
`{"keep": [ids], "other_category": [ids], "fix": [{"id","field","new","why"}], "drop": [{"id","reason","why"}]}` — every input id in exactly one of keep / drop (fixed ids are also in keep). For `alternative_answers` the `new` value is the full JSON list.
Return in at most 8 lines: counts (input / keep / drop by reason / fixes), and anything uncertain.
