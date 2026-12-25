# Difficulty relabel and easy Ukrainian top-up — 2026-12-15

Founder feedback (2026-12-15): the difficulty setting felt no different, "easy" played like "mixed" (mainly in Ukrainian). The setting worked; the labels did not. Each question carried the difficulty its writing model gave it, and a blind rating showed those labels shifted toward hard.

## Founder decisions (decision page, 2026-12-15)

1. Relabel by independent rating: Ukrainian at once, the other languages after measuring. All three showed the same shift, so all four were relabelled.
2. Write about 150 truly easy Ukrainian questions.
3. When the chosen difficulty runs out, serve another silently but record it.
4. "Mixed" = about 40 % easy, 45 % medium, 15 % hard (was equal thirds). Superseded 2026-12-25: 50 / 35 / 15.

Decisions 3 and 4: PR #1256, deployed.

## Relabel

An independent Opus rater, blind to the label, estimated for each question the share of ordinary adult players who would answer. Easy = 60 % or more, medium = 25–59 %, hard = under 25 %. Scope: core questions (approved and waiting), not the extra categories and not the kids topics. Old label, new label and the estimate per question: `relabel-<lang>-core.json` (rows: id, old, new, percent, category), which is also the way back.

| Language | Rated | Changed | Easy before → after | Medium | Hard |
|---|---|---|---|---|---|
| uk | 882 | 459 | 298 → 177 | 468 → 360 | 116 → 345 |
| sk | 843 | 352 | 297 → 219 | 469 → 456 | 77 → 168 |
| cs | 830 | 332 | 291 → 200 | 463 → 490 | 76 → 140 |
| en | 1538 | 658 | 506 → 305 | 840 → 954 | 192 → 279 |

Weak spot: one rater per question, and the Ukrainian batches were rated in a separate pass that came out stricter than the other three languages. A question near a threshold can land on either side.

## Easy Ukrainian top-up

31 themes across the seven core categories, 6 questions each, written natively with an "at least 6 of 10 ordinary adults answer at once" rule; same review as the extra categories (duplicates, tone, source check). 186 written, 179 kept. The same blind rating then set the label: 140 easy, 39 medium. Imported with the subscription fact check: 135 approved by the machine check, 44 wait for a person (beta only). Paid fact-check spend: 0 USD.

Ukrainian core after both steps: easy 317 (243 approved), medium 399 (287), hard 345 (245).

Weekly limit: 58 % before, 62 % after.
