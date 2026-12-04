# #238 — question QA gates, step 3 eval (F1 whole-question fact-check + F3 confidence bar)

**Result (2026-12-03): gate NOT met.** Prompt v2 finished on all 81 rows: 11 of 12 defects caught (1 miss, passes), but false alarms on clean questions are 9 of 40 = 22.5 % (limit 10 %). The first v2 attempt had stopped when the OpenAI credit ran out; the resume ran under the founder's 2 USD cap (spent 1.88 USD). No other model or route was used.

Model: `gpt-5-mini` + web search, direct OpenAI (`LLM_GATEWAY=direct`), unchanged from main.
Set: 12 factual/source defects + 27 fact-check holds + 2 false-alarm controls from `regression_cases.json`, 40 clean `machine:gates-v1` approved questions (`clean_sample.json`, read-only prod SELECT, 20 en / 10 sk / 10 cs).
Gate counted = step 2 source-kind check + step 3 whole-question check. A model-proposed replacement for an unavailable source is a founder check, not counted as a flag.

## Scope of the 18 defects

- In scope here (fact/source, 12): 41b7bf47, 932f7686, d4962854, 6a737928, 85cad3c7, a3e88337, 7a483f8b, 534619bc, 6bb25426, 8a441eeb, 300aafa6 (source part), 8f0a53b1.
- Language only, step 4 / step 5 (6): d4d813af, c2fc5499, bbac6ab1, bd8aa2d7, e1d3a1f7, 4bb75d5b.
- So "17 of 18" cannot apply to step 3 alone; the in-scope bar used here is at most 1 miss of 12.

## Numbers

| Run | Rows answered | Defects caught | Holds caught | False alarms (clean + controls) | Spend |
|---|---|---|---|---|---|
| v1 prompt | 73 (8 clean cut by a script timeout) | 9/12 | 17/27 | 12/34 = 35 % | $2.24 |
| v2 prompt (iteration 1), complete | 81 | 11/12 | 21/27 | 0 of 2 controls; clean 9/40 = 22.5 % (8/40 = 20 % at bar 0.7/0.8) | $2.64 (0.76 + 1.88 resume) |

v1 per confidence bar (0.7 / 0.8 / 0.9): defects 9 / 9 / 9 of 12, holds 16 / 16 / 17 of 27, false alarms 12 / 12 / 12 of 34; precision 0.68 / 0.68 / 0.68, recall 0.64 / 0.64 / 0.67. The bar barely matters: flags come from claim labels, not low confidence.

v1 false alarms were mostly prompt artefacts, fixed in v2 but not yet measured: distractor options and true/false statements treated as claims, "unsupported" without searching, a different-fact excerpt read as a contradiction, 403 sources without a proposed replacement.

Still missed in v2: 6bb25426 (Duden etymology, model accepted the explanation). Precision 0.78, recall 0.82 at bar 0.9.

Clean questions flagged in v2 (bar 0.9), one-line reason each:
- f02be594 (cs): explanation claim "two American engineers invented it" judged contradicted.
- ff335137: model reply had no parsable claims, fail-closed hold (technical, not a verdict).
- a44a78a1: "goofy" stance named after the Disney cartoon judged unsupported.
- 2b8604ff: "liquid explosives in sports-drink bottles" judged contradicted.
- 617a361d: "only decades later" packing-material detail judged contradicted.
- 3fc75662: false premise flagged: rider tipping the bike's front end by squeezing one handlebar control.
- 32b4d4d6: source 404, model proposed a replacement (RFID Wikipedia) and confidence 0.86 under the 0.9 bar; only flagged at 0.9.
- c9985c8f (sk): juniper-berry taste "same as British gin" judged an overstatement.
- 992c9068: "sings in thirteen languages" flagged as a false premise.
Some of these may be real defects in the approved questions (not verified by hand); the rate is counted as flags either way.

Total paid spend this step: **$4.92** (smoke $0.04 + v1 $2.24 + v2 $2.64). Average cost per answered question: 3.1 ¢ (v1), 4.2 ¢ (v2).

## Next

1. Gate not met (false alarms 22.5 % > 10 %), so the whole-question check does not go beyond its new mode. The dry run on 557 questions (17-24 USD) is not approved (founder, 2026-12-03: 2 USD cap on further spend).
2. Options for the founder: a model comparison per the plan (Model a naklady), or a cheaper second-opinion pass only on flagged questions. Each needs a cost estimate under the cap first.

## Re-score after the two checker fixes (2026-12-04, replay, zero paid calls)

Fixes (whole-question checker only): (1) an unparsable reply is retried once, then the result is `unchecked` (a hold for the caller, distinct from "claims failed"); (2) a dead source with every checkable claim supported at the bar passes and carries a proposed source swap for the founder's check. Replay = the recorded v2 model labels run through the current pass rules (`qa_gates_238_eval.py report --tag v2`); no model was called.

- Defects caught: **11 of 12** (unchanged; 6bb25426 still missed).
- Flags on the 40 clean questions at bar 0.9: **9 of 40** (unchanged, 22.5 %). The replay cannot retry, so ff335137 stays `unchecked`; 32b4d4d6 would pass on a dead source, but its recorded confidence 0.86 is under the 0.9 bar, so it still holds on confidence.
- Checker-caused false alarms (per the check below): **2 of 40 = 5 %** (limit 10 %). The other 7 flags are real or unclear question problems.
- Honest limit: the replay does not show the two fixes flipping any recorded row. They are pinned by unit tests; their effect on a live run is not measured.

**The verdicts below were judged by an agent against sources. The founder has not seen them yet.**

| Question | Flag in eval | Agent verdict |
|---|---|---|
| f02be594 | explanation "two American engineers" contradicted | real error in the question |
| 2b8604ff | liquid explosives in sports-drink bottles contradicted | real error |
| 617a361d | "only decades later" contradicted | real error |
| 3fc75662 | false premise (tipping the bike's front end with one control) | real error |
| c9985c8f | juniper taste "same as British gin" | real error |
| a44a78a1 | "goofy" named after the cartoon unsupported | unclear |
| 992c9068 | "sings in thirteen languages" | unclear |
| ff335137 | reply had no parsable claims, held | false alarm caused by the checker (fix 1) |
| 32b4d4d6 | dead source link, claims verified on the web, held | false alarm caused by the checker (fix 2; still held at 0.86, under the 0.9 bar) |
