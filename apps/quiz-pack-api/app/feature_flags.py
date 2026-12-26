"""Feature flags for the #72 generation-quality overhaul.

2026-08: the quality-safeguard flags (``V3_ESCAPE_HATCH``, ``GEN_CRAFT_GUARDS``,
``VETO_ENFORCE``, ``CRAFT_GUARDS_ENFORCE``) now default ON — prod Fly secrets
already set them, so a local/CLI run with nothing set was silently missing the
safeguards (Bedrock field test 2026-08-01). An explicit falsy env value
("0"/"false"/"no"/"off") still disables any of them; see ``_default_on``.
``EXPIRY_CLASSIFICATION`` and ``MCQ_CRITIQUE_TELEMETRY`` stay dormant/off by
default (see ``_truthy``) — neither has been validated yet. Model overrides
(``GENERATION_MODEL``/``CRITIQUE_MODEL``) stay ``None`` by default.

Env-driven on purpose: the generation/scoring/verification layers configure
themselves via inline ``os.getenv()`` (see ``answer_normalizer``,
``multi_model_scorer``, ``fact_verifier``), not the Pydantic ``Settings`` in
``app.config`` (which is infra-only). These flags follow that convention so the
gen layer keeps zero dependency on the settings object.

Do **not** flip ``LLM_GATEWAY`` here — that is a repo-wide gateway switch
(direct ↔ openrouter) affecting verification and scoring too, set at deploy
time, not a #72 flag (see issue plan, Phase 0).
"""

from __future__ import annotations

import os

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in _TRUTHY


def _default_on(value: str | None) -> bool:
    """Like `_truthy`, but the unset/blank default is True, not False.

    2026-08: prod Fly secrets already set these quality-safeguard flags, so a
    local/CLI run with nothing set was silently missing them (Bedrock field
    test 2026-08-01). An explicit falsy value ("0"/"false"/"no"/"off",
    case-insensitive) still disables the flag.
    """
    value = (value or "").strip().lower()
    if not value:
        return True
    return value not in _FALSY


def generation_model() -> str | None:
    """Lever A (Phase 1): override the creative-generation model.

    ``None`` (default) → the generator keeps its current hardcoded default
    (``gpt-4o``). Phase 1 wires this in and defaults it to ``claude-opus-4-8``
    via the OpenRouter remap; dormant until then.
    """
    return os.getenv("GENERATION_MODEL") or None


def critique_model() -> str | None:
    """Lever A (Phase 1): override the critique model.

    ``None`` (default) → the generator keeps its current default
    (``gpt-4o-mini``).
    """
    return os.getenv("CRITIQUE_MODEL") or None


def v3_escape_hatch() -> bool:
    """Lever B (Phase 2): allow a surprising angle from general knowledge so
    long as the factual claim still traces to a source.

    ``True`` by default (2026-08: prod parity — see ``_default_on``); set
    ``V3_ESCAPE_HATCH=0``/``false`` to fall back to the hard-bound
    ``v3_fact_first`` prompt only.
    """
    return _default_on(os.getenv("V3_ESCAPE_HATCH"))


def gen_craft_guards() -> bool:
    """#72 reviewer upgrade (Phase 3): inject the founder-calibrated craft
    guards into the live v3 generation prompt (no stem leak, one sharp hook,
    named wrong assumption, gettable answer, T/F balance + transform-to-MCQ,
    no unguessable open numeric, answer-context payoff).

    ``True`` by default (2026-08: prod parity — see ``_default_on``); set
    ``GEN_CRAFT_GUARDS=0``/``false`` for the byte-identical old prompt.
    """
    return _default_on(os.getenv("GEN_CRAFT_GUARDS"))


def veto_shadow() -> bool:
    """Lever C (Phase 4): run the Answerability/surprise veto in shadow mode —
    log what *would* drop, drop nothing.

    ``False`` (default) → the veto is not consulted at all.
    """
    return _truthy(os.getenv("VETO_SHADOW"))


def veto_enforce() -> bool:
    """#72 reviewer upgrade (Phase 2): promote the Answerability/surprise veto
    from shadow to enforcing — flagged questions are DROPPED.

    ``True`` by default (2026-08: prod parity — see ``_default_on``); turning
    this on implies consultation regardless of ``VETO_SHADOW``. Set
    ``VETO_ENFORCE=0``/``false`` to fall back to shadow-only (see
    ``veto_shadow``).
    """
    return _default_on(os.getenv("VETO_ENFORCE"))


def craft_guards_enforce() -> bool:
    """#72 reviewer upgrade (Phase 2): promote the deterministic craft guards
    (stem answer-leak, T/F key-balance) from shadow to dropping.

    ``True`` by default (2026-08: prod parity — see ``_default_on``); set
    ``CRAFT_GUARDS_ENFORCE=0``/``false`` to run guards in shadow only
    (computed and counted in the stage info, nothing dropped).
    """
    return _default_on(os.getenv("CRAFT_GUARDS_ENFORCE"))


def expiry_classification() -> bool:
    """Issue #76 F-3b: run the post-generation expiry classifier.

    ``False`` (default) → ``GenerationStage`` gets no classifier and behaves
    byte-identically to pre-#76 (``expires_at``/``freshness_tag`` left unset).
    When on, one batched cheap-model call per run classifies each question's
    temporal freshness and the stage stamps a TTL for `current`/`semi-stable`
    questions. Kept dormant so existing tests + the order-e2e gate stay green
    without mocking a new LLM call.
    """
    return _truthy(os.getenv("EXPIRY_CLASSIFICATION"))


def topicality_classification() -> bool:
    """Issue #195: run the post-generation topicality classifier that stamps
    the fresh-question selection boost (``boost_until``).

    ``True`` by default — founder 2026-10-08: it runs on every generation
    (one batched call per generation stage run). Set
    ``TOPICALITY_CLASSIFICATION=0``/``false`` to leave every question unboosted.
    """
    return _default_on(os.getenv("TOPICALITY_CLASSIFICATION"))


def local_scope_classification() -> bool:
    """Issue #206: label every question the corpus importer inserts with the
    country it is tied to (``local_scope``), so "skip local questions" works
    for new rows without a manual step.

    ``True`` by default — founder 2026-10-15: new questions are labelled the
    same way as the existing corpus. Set ``LOCAL_SCOPE_CLASSIFICATION=0`` to
    import unlabelled; ``scripts/classify_local_scope.py`` picks those up.
    """
    return _default_on(os.getenv("LOCAL_SCOPE_CLASSIFICATION"))


def naturalness_check() -> bool:
    """#211: on import, check every new native sk/cs corpus row for calques and
    empty home hooks and record the verdict (a label, never a gate). Default
    on; ``NATURALNESS_CHECK=0`` imports unchecked and
    ``scripts/check_naturalness.py`` picks those rows up later.
    """
    return _default_on(os.getenv("NATURALNESS_CHECK"))


def naturalness_autofix() -> bool:
    """#211 211.4: on import, replace a flagged sk/cs row's text with the
    check's smallest-edit rewrite (the original stays in provenance). Founder
    2026-10-23 chose auto-fix over label-only; OFF until the second blind
    round of the stricter rewrites passes (``NATURALNESS_AUTOFIX=1``).
    """
    return _truthy(os.getenv("NATURALNESS_AUTOFIX"))


def mcq_critique_telemetry() -> bool:
    """Lever D (Phase 4): run the self_critique judge over the MCQ sub-batch
    questions as **telemetry** — annotate each kept question with a
    ``critique_score``, drop nothing.

    ``False`` (default) → the per-pattern MCQ sub-batch path stays
    critique-free (the shipped architecture, no extra LLM call per MCQ
    question). This restores the RC-7 MCQ quality signal that the text
    best-of-N path already records, without re-introducing the ~57-question
    over-generation the sub-batch path was built to replace.
    """
    return _truthy(os.getenv("MCQ_CRITIQUE_TELEMETRY"))


# --- #135 gen-pipeline founder feedback round 2 (2026-08-03) -----------------
# Every quality-relevant knob below is env-switchable on purpose: the founder's
# condition on the call-count diet (D6) was that old and new values both stay
# reachable via config, so a future quality drop can be traced by flipping one
# env var, not by a git archaeology session. Old→new values are logged in
# docs/issues/issue-135-… § Setting changes.


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    """Integer env override with a floor; falls back to ``default`` on junk."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def verify_model() -> str | None:
    """#135 D9: override the fact/logical-verification arbiter model.

    ``None`` (default) → the factory ``VERIFY`` role (deepseek-v4-pro since
    2026-08-03, the founder's cheaper-arbiter carve-out). Set ``VERIFY_MODEL``
    (e.g. ``gemini-3.1-pro-preview``) to switch back.
    """
    return os.getenv("VERIFY_MODEL") or None


def answerability_model() -> str | None:
    """#135 D10: override the round-trip answerability-check model.

    ``None`` (default) → the factory ``ANSWERABILITY`` role.
    """
    return os.getenv("ANSWERABILITY_MODEL") or None


def answerability_check() -> bool:
    """#135 D10 (T4): early round-trip answerability check after dedup.

    ``True`` by default — founder-approved as a real early gate ("placed as
    EARLY as possible … also catches unclear phrasing/format"). Set
    ``ANSWERABILITY_CHECK=0`` to remove the stage entirely.
    """
    return _default_on(os.getenv("ANSWERABILITY_CHECK"))


def casual_player_gate() -> str:
    """#201: the "casual player" check in ScoringStage — ``off`` / ``shadow`` / ``on``.

    ``CASUAL_PLAYER_GATE=1`` drops questions a casual adult in the player's
    country has no real chance at (or whose stem gives the answer away);
    ``shadow`` only records the verdict. Default ``off`` until the founder's
    blind comparison (issue-201 201.4) shows no quality loss.
    """
    raw = (os.getenv("CASUAL_PLAYER_GATE") or "").strip().lower()
    if raw == "shadow":
        return "shadow"
    return "on" if raw in _TRUTHY else "off"


def casual_player_applies(category: str | None) -> bool:
    """#201: whether the casual-player check covers ``category``.

    One switch for both readers — ScoringStage (runs the check) and the
    answerability checker (skips its open-text ``wrong_answer`` drop, which a
    pre-cutoff blind model fails on every fair post-cutoff question).
    ``CASUAL_PLAYER_CATEGORIES`` is a comma list, default ``entertainment``.
    """
    if casual_player_gate() == "off" or not category:
        return False
    raw = os.getenv("CASUAL_PLAYER_CATEGORIES") or "entertainment"
    return category.strip().lower() in {
        c.strip().lower() for c in raw.split(",") if c.strip()
    }


def casual_player_floor() -> int:
    """#201: minimum estimated % of casual adults who'd get it (default 25)."""
    return _int_env("CASUAL_PLAYER_FLOOR", 25, minimum=0)


def overgen_multiplier() -> int:
    """#135 D6 (T5): best-of-N over-generation factor.

    Default **2** (was 3 until 2026-08-03 — call-count diet, founder
    confirmed). Set ``OVERGEN_MULTIPLIER=3`` to restore the old breadth.
    """
    return _int_env("OVERGEN_MULTIPLIER", default=2)


def duel_ring_neighbours() -> int:
    """#135 D6 (T5): pairwise-duel ring width (neighbours per candidate).

    Default **3** (was 5 until 2026-08-03 — call-count diet, founder
    confirmed). Set ``DUEL_RING_NEIGHBOURS=5`` to restore the old ring.
    """
    return _int_env("DUEL_RING_NEIGHBOURS", default=3)


def judge_quorum() -> int:
    """#159 (gen-review P4): minimum count of REAL judge verdicts a question
    needs before the ship gate may act on its score.

    Default **2** — one judge of three is not a panel, and #147 already
    established that an unjudged question is withheld. ``JUDGE_QUORUM=1`` is
    the rollback lever only (restores the pre-#159 single-judge gate); raising
    or lowering it otherwise is a threshold change gated by P6 (eval data +
    founder approval).
    """
    return _int_env("JUDGE_QUORUM", default=2)


def gate_v2() -> bool:
    """#135 D7 (T6): the redesigned scoring gate — 5 dimensions, a 3-family
    judge panel (GPT + Gemini + cheap Chinese frontier), ONE call per judge
    with reasoning-first structured output.

    ``False`` by default — the founder's condition is a calibration-set
    validation (old vs new vs founder ratings, ``scripts/validate_gate_v2.py``)
    BEFORE the default flips. Set ``GATE_V2=1`` to enable.
    """
    return _truthy(os.getenv("GATE_V2"))


def gate_v2_clustered() -> bool:
    """#135 T6 fallback (founder go 2026-08-04): split the gate-v2 panel call
    into 2 cluster calls per judge — fun (spark/surprise/tellability) and
    craft (framing/answerability) — the middle ground between one call per
    dimension (v1) and all dims in one call (v2).

    Only meaningful with ``GATE_V2`` on. ``False`` by default — same flip
    condition as ``GATE_V2`` (calibration-set validation + founder go).
    Set ``GATE_V2_CLUSTERED=1`` to enable.
    """
    return _truthy(os.getenv("GATE_V2_CLUSTERED"))


# --- #166 D21b — founder-approved pipeline slim-down (2026-08-24) -------------
# Fable 5 + the direct v1 prompt is the canonical prod generation config;
# best-of-N (critique + pairwise duels) and the LLM judge gate leave the flow —
# on D21b data neither predicts fun (Spearman ≤ .21) nor catches real errors
# (recall 0/6). Deterministic craft/distractor gates stay. Every removal keeps
# an env rollback lever, per the #135 traceability convention above.


def direct_generation_default() -> bool:
    """#166: direct generation is the prod default — no fact sourcing, the
    generator's generic (direct v1) prompt path carries the batch.

    ``True`` by default. Set ``DIRECT_GENERATION=0`` to restore the grounded
    sourcing + v3 fact-first flow. An order whose server-side
    ``generation_mode`` column is ``"direct"`` stays direct regardless (#157).
    """
    return _default_on(os.getenv("DIRECT_GENERATION"))


def generation_prompt_version() -> str:
    """#166: prompt template version for the generic (non-fact) generation path.

    Default ``direct_v1`` (``question_generation_direct.md`` — 8.01 @ n=70,
    0 factual errors in D21b). Set ``GEN_PROMPT_VERSION=v2_cot`` to restore
    the pre-#166 default template.
    """
    return (os.getenv("GEN_PROMPT_VERSION") or "").strip() or "direct_v1"


def gen_house_style() -> bool:
    """#203 203.9: append the house style (``prompts/house_style.md`` — the
    founder's taste brief, hard rules, and for sk/cs the home-country share)
    to every generation prompt as its own section after the order brief.

    OFF by default until the blind round; ``GEN_HOUSE_STYLE=1`` turns it on.
    The #202 weekly job ignores this secret: ``fresh_pins`` sets it from
    ``FRESH_HOUSE_STYLE`` instead.
    """
    return _truthy(os.getenv("GEN_HOUSE_STYLE"))


def gen_house_style_v2() -> bool:
    """#211: house style v2 — sk/cs written natively (examples from the
    founder's 9-10 sk/cs ratings, no bolted-on home hook, no English calques)
    and the "every part of the question earns its place" rule for all
    languages. Also swaps the English output-language override for a native
    sk/cs one. OFF until the founder's blind round (``GEN_HOUSE_STYLE_V2=1``).
    """
    return _truthy(os.getenv("GEN_HOUSE_STYLE_V2"))


def gen_plain_stem() -> bool:
    """#261: plain, direct questions. Appends the plain-stem rule (about four
    in five questions one direct sentence, aim ≤ 15 words, cap 18; about one
    in five a short context + the question, two sentences, cap 22; the
    interesting fact goes to ``explanation``) to every adult generation
    prompt except the open puzzle slice, and drops stems that break it
    (``craft_guards.plain_stem_reason``) or push the context form past its
    batch share. ON by default for all new questions (founder 2026-12-13);
    ``GEN_PLAIN_STEM=0`` is the off-switch, byte-identical to before #261.
    """
    return _default_on(os.getenv("GEN_PLAIN_STEM"))


def gen_checked_claims() -> bool:
    """#238: fewer wrong explanations. Appends the checked-claims rule to
    every generation prompt (kids and open puzzle included): the explanation
    and any context sentence carry only facts the writer is as sure of as of
    the answer, no side details, no unsupported superlatives, no changing
    figures, nothing added when writing in another language. Why: the
    2026-12 subscription fact-check pulled 746 of 4,207 approved questions,
    550 of them for a claim in the explanation while the answer was right.
    ON by default for all new questions (founder 2026-12-20, after the
    comparison run: 13 of 99 pulled without the rule, 6 of 99 with it);
    ``GEN_CHECKED_CLAIMS=0`` is the off-switch, byte-identical to before.
    """
    return _default_on(os.getenv("GEN_CHECKED_CLAIMS"))


def best_of_n() -> bool:
    """#166: best-of-N over-generation + critique + pairwise duels, now OFF
    by default (duels already ruled out in D21 #164; critique added no signal
    on D21b). Set ``BEST_OF_N=1`` to restore the full selection pipeline.
    """
    return _truthy(os.getenv("BEST_OF_N"))


def judge_gate() -> bool:
    """#166: the LLM judge panel in ScoringStage, now OFF by default — the
    stage keeps its deterministic craft-guard and distractor gates but makes
    no judge calls and cannot fail on judge quorum. Set ``JUDGE_GATE=1`` to
    restore the panel (quorum semantics per ``judge_quorum`` return too).
    """
    return _truthy(os.getenv("JUDGE_GATE"))


def judge_models() -> list[str] | None:
    """#135 T2: override the gate judge panel (comma-separated factory ids).

    ``None`` (default) → role defaults (``SCORE_OPENAI``/``SCORE_GOOGLE`` and,
    under ``GATE_V2``, ``SCORE_THIRD``). Example:
    ``JUDGE_MODELS=gpt-5.6-sol,gemini-3.1-pro-preview,glm-5.1``.
    """
    raw = (os.getenv("JUDGE_MODELS") or "").strip()
    if not raw:
        return None
    models = [m.strip() for m in raw.split(",") if m.strip()]
    return models or None


# ── #170 coverage-driven dedup (D5) ──────────────────────────────────────────
# Read ONLY by the corpus CLI (`scripts/generate_pack.py`) and the replay
# harness (`scripts/replay_dedup_json.py`). `app/worker/tasks.py` never reads
# them, so a mis-set prod secret cannot change a customer pack (locked 3).
# Every default is OFF except the gray-zone judge (founder 2026-10-22).


def coverage_steering() -> bool:
    """#170 D3/D4: coverage-map steering of the DIRECT generation branch.

    ON, `scripts/generate_pack.py` injects a `CoverageAllocator` into
    `GenerationStage`, which adds the allocated subtopic to the prompt's
    topic list and fills the (today empty) avoid slot with that cell's recent
    question texts. Requires the live corpus (`--dedup-store pgvector` +
    `DATABASE_URL`) — with the noop store the CLI refuses to start rather
    than steer against an empty map."""
    return _truthy(os.getenv("COVERAGE_STEERING"))


def dedup_qa_embedding() -> bool:
    """#170 D2: question+answer embedding branch of `DedupStage`."""
    return _truthy(os.getenv("DEDUP_QA_EMBEDDING"))


def answer_cap() -> bool:
    """#170 D6: per-category repeated-answer cap (the cap value lives in the
    strictness profile; this flag only toggles its enforcement)."""
    return _truthy(os.getenv("ANSWER_CAP"))


def dedup_strictness_per_category() -> str | None:
    """#170 D6: raw `DEDUP_STRICTNESS_PER_CATEGORY` profile string
    (parsed by `app.orchestrator.stages.strictness.parse_strictness`)."""
    raw = (os.getenv("DEDUP_STRICTNESS_PER_CATEGORY") or "").strip()
    return raw or None


def dedup_grayzone_judge() -> bool:
    """#170 D7: pairwise same-fact judge for cosine 0.70–0.85. Independent of
    `JUDGE_GATE` / the session-mode judge cut — it is a dedup verdict, not a
    quality judge.

    Default ON (founder 2026-10-22): on the 2026-10-01 corpus batch it caught
    50 of 80 hand-dropped duplicates the 0.85 cosine missed, plus 15 the
    review had let through, with no wrong drop. ``DEDUP_GRAYZONE_JUDGE=0``
    turns it off."""
    return _default_on(os.getenv("DEDUP_GRAYZONE_JUDGE"))


def dedup_cross_language() -> bool:
    """#229 fix 2: a native sk/cs corpus candidate is also compared with the
    English corpus (same normalized answer + nearest English neighbours) and
    the same-fact judge decides. Only active while the gray-zone judge is on.
    Default ON (founder 2026-12-04); ``DEDUP_CROSS_LANGUAGE=0`` turns it off."""
    return _default_on(os.getenv("DEDUP_CROSS_LANGUAGE"))


def grayzone_judge_max_calls() -> int | None:
    """#170 D7: per-run call budget for the gray-zone judge; `None` → module
    default (20). A non-integer value is a configuration error, not a silent
    default — fail loud."""
    raw = (os.getenv("GRAYZONE_JUDGE_MAX_CALLS") or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(
            f"GRAYZONE_JUDGE_MAX_CALLS must be an integer, got {raw!r}"
        ) from exc


DEFAULT_PACK_BATCH_SCHEDULE = (1, 2, 4, 8)


def pack_batch_schedule() -> tuple[int, ...]:
    """#182: generation batch sizes of a customer pack, round by round; the
    last value repeats until the target is met (founder 2026-09-18: 1 → 2 →
    4 → 8 → 8 → rest — the first question must reach the player as fast as
    possible, batch-level caps are not what a custom pack is about). Env
    ``PACK_BATCH_SCHEDULE="1,2,4,8"``; empty or ``0`` = single-batch walk
    (one generation call for the whole target, persist at the very end) —
    the rollback lever. Junk falls back to the default."""
    raw = (os.getenv("PACK_BATCH_SCHEDULE") or "").strip()
    if raw == "":
        return DEFAULT_PACK_BATCH_SCHEDULE
    if raw == "0":
        return ()
    try:
        sizes = tuple(int(x) for x in raw.split(",") if x.strip())
    except ValueError:
        return DEFAULT_PACK_BATCH_SCHEDULE
    if not sizes or any(n < 1 for n in sizes):
        return DEFAULT_PACK_BATCH_SCHEDULE
    return sizes


def pack_max_ask() -> int:
    """#228: most questions one customer round may ask the generator for when
    it over-asks to cover the gates' losses. Env ``PACK_MAX_ASK`` (default 16)."""
    return _int_env("PACK_MAX_ASK", default=16)


def pack_topup_extra_rounds() -> int:
    """#228: customer-pack rounds allowed beyond the ones the batch schedule
    needs (was a fixed 2). Env ``PACK_TOPUP_EXTRA_ROUNDS`` (default 4)."""
    return _int_env("PACK_TOPUP_EXTRA_ROUNDS", default=4)


def pack_topup_time_budget_s() -> float:
    """#228: no new customer round starts after this many seconds, so a slow
    order ends on what it has (the floor check decides) instead of being
    killed mid-round by ``STAGE_TIMEOUT_SECONDS``. Env
    ``PACK_TOPUP_TIME_BUDGET_S``; default 80 % of the stage timeout."""
    stage_timeout = float(os.getenv("STAGE_TIMEOUT_SECONDS", "1200") or 1200)
    return float(_int_env("PACK_TOPUP_TIME_BUDGET_S", default=int(stage_timeout * 0.8)))


def pack_deepen() -> bool:
    """#228 228.2: when a customer round loses most of its questions, the next
    rounds get new angles inside the player's request
    (``orchestrator/stages/subthemes.py``). Needs ``PACK_SUBTHEMES``. OFF until
    the five-topic trial (228.7); ``PACK_DEEPEN=1`` turns it on, OFF is
    behaviour-identical to before."""
    return _truthy(os.getenv("PACK_DEEPEN"))


def pack_library_fill() -> bool:
    """#228 228.4: the last missing questions of a customer pack that would be
    delivered short come from closely matching approved questions
    (``orchestrator/stages/library_fill.py``). OFF until the five-topic trial
    (228.7); ``PACK_LIBRARY_FILL=1`` turns it on."""
    return _truthy(os.getenv("PACK_LIBRARY_FILL"))


def pack_library_deadline_s() -> float:
    """#228 228.4: the library fill starts only this early in the stage. It is
    an extra, so it must never push an order that can already be delivered over
    ``STAGE_TIMEOUT_SECONDS``: two minutes stay free for it and the saving."""
    return float(os.getenv("STAGE_TIMEOUT_SECONDS", "1200") or 1200) - 120.0


def pack_subthemes() -> bool:
    """#203 203.9 changes 2 + 4: split a customer pack into narrow sub-themes
    (3-4 questions each) and drop a question whose embedding cosine to one
    already in the pack reaches the corpus threshold.

    Read only by the customer-pack worker (``app/worker/tasks.py``); the corpus
    CLI and the #202 weekly job never ask for sub-themes. ``False`` by default
    until the founder's blind round; OFF is behaviour-identical to before.
    """
    return _truthy(os.getenv("PACK_SUBTHEMES"))


def pack_same_fact_judge() -> bool:
    """Customer packs: the gray-zone judge's pairwise "same fact?" verdict
    between each new question and its nearest questions already in the pack
    (`DedupStage(in_pack_judge=...)`). Default ON: without it nothing stops a
    true/false rewording of a question already in the pack (2026-11-18 LEGO
    kids pack). Read only by the customer worker and ``--customer-order``;
    ``PACK_SAME_FACT_JUDGE=0`` turns it off."""
    return _default_on(os.getenv("PACK_SAME_FACT_JUDGE"))


def explanation_repair() -> bool:
    """#238: when the whole-question fact-check of a new corpus question
    fails only on claims in the explanation, the importer has the disputed
    claims removed and runs the language gate and the fact-check again on the
    new text; the question is approved only if they pass, otherwise it is
    held with its original text as before (``corpus/explanation_repair.py``).
    A fail in the question or the answer is never repaired. Founder
    2026-12-20: on. ``EXPLANATION_REPAIR=0`` is the off-switch and is
    behaviour-identical to before the step existed.
    """
    return _default_on(os.getenv("EXPLANATION_REPAIR"))


def pack_language_fix() -> bool:
    """Custom packs: before each round is saved, the #211 naturalness check
    (with a pack note: names, punctuation, answer and explanation) fixes
    wording, spelling, names and punctuation of sk/cs/uk questions, all
    audiences. Every proposed edit is recorded on the question
    (``provenance.extra.text_edits``) and counted in the round's step_log
    entry. Founder 2026-11-18: on for all custom packs, after a measured run
    (28 trial questions: 9 fixed, no number or answer changed, about $0.20
    per pack of 30). On by default; ``PACK_LANGUAGE_FIX=0`` is the rollback
    lever and is behaviour-identical to before the step existed.
    Read only by the customer-pack worker (``app/worker/tasks.py``).
    """
    return _default_on(os.getenv("PACK_LANGUAGE_FIX"))
