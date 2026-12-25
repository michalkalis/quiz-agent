# Ukrainian extra categories and kids topics — 2026-12-15

Founder request (2026-12-15): Ukrainian lacked the rotating extra categories and the kids topics; generate them for a car trip the next day, leave about 10 % of the weekly subscription limit.

## Result (all in production, written natively in Ukrainian on the subscription)

| Extra category | Inserted | Approved by machine check | Beta only (waits for a person) |
|---|---|---|---|
| Harry Potter | 71 | 48 | 23 |
| Superheroes | 63 | 32 | 31 |
| Video games | 73 | 50 | 23 |
| Hunger Games | 75 | 42 | 33 |
| Dune | 65 | 38 | 27 |
| Christmas customs (Ukrainian first) | 76 | 38 | 38 |
| Techno (window opens 2026-12-23) | 74 | 33 | 41 |

Kids topics, 128 questions, all beta only (kids content the founder has not rated): dinosaurs 21, gross but true 22, LEGO 21, Minecraft 22, Harry Potter 20, spies and codes 22, across the three age bands.

Not written: animation (window ends 2026-12-22) and film fairy tales (a Czech and Slovak theme).

Names for the Ukrainian categories and topics: PR #1250. A category shows in Ukrainian only when it has a Ukrainian name and enough playable questions; the App Store build counts approved questions only, so it shows none yet (each has fewer than 60 approved).

Weekly limit: 49 % before, 58 % after. Paid fact-check spend: 0 USD.

## Open points

- Kids: the street name "Алея Діаґон" was not confirmed against the Ukrainian book edition; two facts for ages 4–6 (Antarctica once warmer, the crest of Cryolophosaurus) were not re-checked online.
- The source check (second review pass) gave thin verdicts for some customs questions; the import added an independent fact check on top.
- Difficulty labels: a blind rating of 120 live Ukrainian questions showed labels shifted toward hard (labelled easy: about half truly easy; labelled medium: mostly hard). Decision with the founder.

## Files

`themes.json`, `prompt.py`, `run.sh` (generation), `review.py`, `review_all.sh`, `merge.py` (review), `approved-*.json` and `kids/` (what was imported), `extra_import.sh`, `kids_import.sh`. Raw generation output and logs stay local.
