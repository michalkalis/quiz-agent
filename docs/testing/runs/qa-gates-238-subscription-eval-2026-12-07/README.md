# #238 — question QA gates: whole-question fact-check on the Claude subscription (2026-12-07)

**Result: Opus on the subscription matches gpt-5-mini on recall but is stricter on clean questions (14/40 flagged vs 9/40); Sonnet is cheaper and faster but misses 2 of the 7 confirmed findings. Not a clear drop-in replacement; see recommendation.**

Zero paid calls: `session:opus` / `session:sonnet` via `claude -p` (claude.ai login, `ANTHROPIC_API_KEY` scrubbed from the subprocess env by `session_cli.py`; the eval additionally blanks OPENAI/ANTHROPIC/OPENROUTER keys when `--model session:*`). Cost 0.0c on every row. Same 81 rows as `../qa-gates-238-eval-2026-12-02/results_v2.jsonl`, same prompt (v2 `whole_question_check.build_prompt`), same source fetch (`fetch_source`), same pass rules and bar 0.9 (`flagged()` replay). 3 concurrent calls, `--max-turns 8`, 420 s timeout.

## Numbers (flag = held by step 2+3 gate at bar 0.9)

| | gpt-5-mini (v2) | session:opus | session:sonnet |
|---|---|---|---|
| Rows answered | 81 | 80 + 1 unchecked | 81 |
| Agreement with gpt-5-mini (flag/pass) | n/a | 65/81 = 80 % | 65/81 = 80 % |
| Defects caught (12) | 11 | 12 | 11 |
| Holds caught (27) | 21 | 24 | 17 |
| The 7 confirmed findings caught | 7 of 7 | 7 of 7 | 5 of 7 (misses f02be594, c9985c8f) |
| Clean flagged (40) | 9 (22.5 %) | 14 (35 %) | 9 (22.5 %) |
| False-alarm controls flagged (2) | 0 | 1 (c90959f3) | 0 |
| Failures / unchecked | 1 (ff335137, parse) | 1 (f3fbe279: hit 8-turn limit) | 0 |
| Wall s/question mean / median / max | not recorded | 24.9 / 23.4 / 109 | 15.2 / 12.7 / 35 |

Claim-level view (bar 0.0, ignores confidence): defects 11/11/11 of 12 for all three; holds 21 / 14 / 12 of 27; clean 8 / 9 / 7 of 40. So Opus's extra 12th defect (6bb25426, the Duden etymology gpt-5-mini missed) is NOT a real catch: Opus passed it with confidence 0.85, held only by the 0.9 bar. All three models miss it on claims.

Note: "the 7 confirmed findings" = the 5 real + 2 unclear verdicts in `../qa-gates-238-eval-2026-12-02/README.md` (agent-judged; no `founder-review-7.json` exists in the repo, so that table is the reference).

## Flags on questions gpt-5-mini passed (11 read by hand against the question and the model's cited evidence)

Opus-only clean flags (6):
- f4803db4 (Pfeilstorch), ccf9c9d4 (Seznam), e3998388 (d20 opposite faces), 241d59e8 (Slnko v sieti): verdict pass, no claim problem, confidence 0.85-0.88 under the 0.9 bar. **Not a factual problem**: calibration, not a finding.
- bdd00890 (wasabi): real but minor. Explanation says real wasabi loses flavour "in a few minutes"; the cited source says about a quarter of an hour and not totally tasteless.
- eb459051 (jaternica): claim "Slovaks no longer use the word jatra" has no source; unclear, probably an unsupported generalisation.
Control c90959f3 (willow "first tree to bud"): source says "one of the first"; a defensible nitpick but counted as a false alarm by design.
Sonnet-only clean flags: ccf9c9d4 and eb459051 as above, plus bd19b87f and a9d91852 (not hand-read; only 2 more beyond the shared ones).
Holds Opus flagged that gpt passed (6bb25426 defect, 5cd7218e, 8d997468, 9a188120): 5cd7218e has an unsupported claim (Labe named "by tradition"); the other three are confidence-bar only (0.78-0.88).

Real flags Opus found that gpt-5-mini did not: 1 minor (bdd00890), 1 unclear (eb459051). Flags gpt-5-mini raised that Opus passed: 3 (2 holds, ff335137 which was a parse failure, not a verdict).

## Notes and limits

- Opus is less confident than gpt-5-mini: most extra flags sit at 0.78-0.88. At claim level its false-alarm rate (9/40) is about gpt-5-mini's (8/40). The 0.9 bar was calibrated on gpt-5-mini; for Opus it would need its own calibration run.
- One Opus failure is a fail-closed `unchecked` after 9 turns (web-search loop); the same row passed on Sonnet. Subscription calls add a tail (max 109 s).
- Single run per model, n = 81 (12 defects, 40 clean): differences of 1-3 rows are noise. Sonnet recall on holds is lower (12 vs 21 at claim level).
- Production gate untouched (`PinnedFactVerifier` still pins gpt-5-mini direct). Only `scripts/qa_gates_238_eval.py` gained `--model`, `--concurrency`, `--out-dir`, plus `model` and `wall_s` per row.
- Not measured: Fable, a bar re-calibration, subscription rate limits under the real import load (557+ questions), whether the weekly Claude limit would tolerate it.

Raw results: `results_opus.jsonl`, `results_sonnet.jsonl` (same format as v2, plus `model`, `wall_s`).
Reproduce: `LLM_SESSION_CONCURRENCY=3 python scripts/qa_gates_238_eval.py run --tag opus --model session:opus --concurrency 3 --out-dir <dir>`.
