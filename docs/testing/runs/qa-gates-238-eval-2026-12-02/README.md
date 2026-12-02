# #238 — question QA gates, step 3 eval (F1 whole-question fact-check + F3 confidence bar)

**Result: gate NOT confirmed. The run stopped because the OpenAI API credit ran out** (`429 insufficient_quota, credit_balance_exhausted`) partway through prompt v2. No other model or route was used.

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
| v2 prompt (iteration 1) | 18, then credit ran out | 11/12 (8 by the model, 3 by source kind) | 7/7 answered | not measured | $0.76 |

v1 per confidence bar (0.7 / 0.8 / 0.9): defects 9 / 9 / 9 of 12, holds 16 / 16 / 17 of 27, false alarms 12 / 12 / 12 of 34; precision 0.68 / 0.68 / 0.68, recall 0.64 / 0.64 / 0.67. The bar barely matters: flags come from claim labels, not low confidence.

v1 false alarms were mostly prompt artefacts, fixed in v2 but not yet measured: distractor options and true/false statements treated as claims, "unsupported" without searching, a different-fact excerpt read as a contradiction, 403 sources without a proposed replacement.

Still missed in v2: 6bb25426 (Duden etymology, model accepted the explanation).

Total paid spend this step: **$3.04** (smoke $0.04 + v1 $2.24 + v2 $0.76). Average cost per answered question: 3.1 ¢ (v1), 4.2 ¢ (v2).

## Next

1. Top up the OpenAI credit, then `scripts/qa_gates_238_eval.py run --tag v2` resumes only the 63 unanswered rows (~$2.70).
2. If false alarms stay above 10 % after the second prompt iteration, the founder gets the model comparison (plan, Model a náklady).
