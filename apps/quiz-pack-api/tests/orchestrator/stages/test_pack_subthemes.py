"""#203 203.9 — customer packs split into narrow sub-themes (``PACK_SUBTHEMES``)
plus the in-pack cosine check, run through the REAL #182 round walk.

Why the real walk: TopUpStage retargets ``ctx.target_count`` to each round's
shortfall (1, 2, 4, 8, 8, 7 for a 30-pack), so a planner tested against one
generation call proves nothing about quotas, totals or retries. Every walk
below drives ``TopUpStage(batch_schedule=(1, 2, 4, 8))`` with the real
GenerationStage, DedupStage and CompositionStage; only the LLM edges
(generator, planner, embeddings) and the database (persist) are fakes.

What each test protects:

- the founder's shape (3-4 questions per narrow sub-theme) without slowing
  the first question (#182) or missing the exact pack size;
- a question lost to verification is owed again, and a retried attempt
  continues the plan it already started instead of re-splitting a half-built
  pack (which would overshoot every quota);
- the planner can never fail a paid order;
- flag off, and every non-customer path (corpus CLI, #202), stays as before;
- two sub-themes generated concurrently cannot see each other, so a
  paraphrase is caught by the in-pack cosine, which word overlap misses.
"""

from __future__ import annotations

import asyncio
import random
import uuid
from collections import Counter
from typing import Any

import pytest
from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.stages import subthemes
from app.orchestrator.stages.composition import CompositionStage
from app.orchestrator.stages.dedup import DedupStage
from app.orchestrator.stages.generation import GenerationStage
from app.orchestrator.stages.topup import TopUpStage
from quiz_shared.models.question import Question

from tests.orchestrator.stages.test_topup import (
    _CountingSink,
    _FakeDropStage,
    _FakePersistStage,
)

SUBTHEMES = [f"sub-theme {c}" for c in "ABCDEFGHI"]  # ceil(30 / 3.5) = 9
WHOLE_TOPIC = ["Harry Potter"]


def _question(
    n: int, text: str | None = None, answer: str | None = None, topic: str | None = None
) -> Question:
    # Token-disjoint texts/answers, so word-overlap dedup never fires by
    # accident and only what a test scripts can collide.
    return Question(
        id=f"q_{n}",
        question=text or f"fact{n} alpha{n}x beta{n}y?",
        correct_answer=answer or f"answer{n}",
        topic=topic or f"label {n}",
        category="history",  # a real id: the stage drops `general` (2026-11-21)
        difficulty="medium",
    )


class _Generator:
    """Deterministic stand-in for AdvancedQuestionGenerator: fresh questions
    per call; `scripted[call_no]` replaces the first texts of that call."""

    def __init__(self, scripted: dict[int, list[tuple[str, str]]] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._n = 0
        self._scripted = scripted or {}
        self.on_call = None

    async def generate_questions(self, **kwargs: Any) -> list[Question]:
        self.calls.append(kwargs)
        if self.on_call is not None:
            self.on_call()
        script = self._scripted.get(len(self.calls), [])
        # A model labels every question of one narrow sub-theme the same way:
        # CompositionStage's per-topic cap (2 per 30-pack) must not trim a
        # 3-4 question sub-theme. Whole-topic calls get varied labels.
        themed = kwargs["topics"] != WHOLE_TOPIC
        out = []
        for i in range(kwargs["count"]):
            self._n += 1
            text, answer = script[i] if i < len(script) else (None, None)
            out.append(
                _question(self._n, text, answer, "Harry Potter" if themed else None)
            )
        return out


class _Planner:
    def __init__(self, names: list[str] | None = SUBTHEMES, raises: bool = False) -> None:
        self.names = names
        self.raises = raises
        self.calls: list[tuple[str, str, int]] = []
        self.kwargs: list[dict[str, Any]] = []
        self.release: asyncio.Event | None = None

    async def propose_subthemes(self, request: str, language: str, count: int, **kw):
        self.calls.append((request, language, count))
        self.kwargs.append(kw)
        if self.release is not None:
            await self.release.wait()
        if self.raises:
            raise RuntimeError("planner down")
        return None if self.names is None else self.names[:count]


    # #228 228.2: angles the (scope-checked) planner offers when asked to deepen.
    angles: list[str] | None = None

    async def propose_angles(
        self, request, language, count, tried, accepted, audience=None
    ):
        self.deepened = getattr(self, "deepened", [])
        self.deepened.append((count, list(tried), list(accepted)))
        return self.angles


class _Store:
    """Embeddings + an empty corpus. Unscripted texts get random 256-dim
    vectors (pairwise cosine ~0.06 ± 0.06, far below 0.85)."""

    def __init__(self, vectors: dict[str, list[float]] | None = None) -> None:
        self.vectors = vectors or {}
        self.embedded: list[str] = []
        self.query_embeddings: list[Any] = []

    async def embed(self, text: str) -> list[float]:
        self.embedded.append(text)
        if text in self.vectors:
            return self.vectors[text]
        rng = random.Random(text)
        return [rng.gauss(0, 1) for _ in range(256)]

    async def find_duplicates(self, question_text: str, threshold: float = 0.85, **kw):
        self.query_embeddings.append(kw.get("query_embedding"))
        return []


def _ctx(target: int = 30, audience: str | None = None) -> OrderContext:
    return OrderContext(
        order_id=uuid.uuid4(),
        prompt="Harry Potter",
        language="en",
        target_count=target,
        theme="Harry Potter",
        direct_generation=True,
        audience=audience,
    )


def _walk(
    gen: _Generator,
    planner: _Planner,
    *,
    store: _Store | None = None,
    persist: _FakePersistStage | None = None,
    verify=None,
    customer_order: bool = True,
    in_pack_cosine: bool = True,
    **topup: Any,
) -> TopUpStage:
    return TopUpStage(
        GenerationStage(gen, customer_order=customer_order, subtheme_planner=planner),
        verify or _FakeDropStage("verifying", 0),
        _FakeDropStage("scoring", 0),
        DedupStage(store or _Store(), None, in_pack_cosine=in_pack_cosine),
        composition_stage=CompositionStage(),
        persist_stage=persist or _FakePersistStage(),
        batch_schedule=(1, 2, 4, 8),
        **topup,
    )


async def _run(stage: TopUpStage, ctx: OrderContext) -> StageResult:
    # A walk that waits on something it should not would hang, not fail.
    return await asyncio.wait_for(stage.run(ctx, _CountingSink()), timeout=5)


def _counts(ctx: OrderContext) -> Counter:
    return Counter(subthemes.stamp_of(q) for q in ctx.questions)


def _quotas(ctx: OrderContext) -> dict[str, int]:
    return {p["name"]: p["quota"] for p in ctx.subtheme_plan or []}


@pytest.fixture
def subthemes_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PACK_SUBTHEMES", "1")


@pytest.mark.usefixtures("subthemes_on")
async def test_round_one_whole_topic_then_subtheme_quotas_fill_the_pack() -> None:
    """The founder's shape: 30 questions = round 1 on the whole topic (first
    question fast, #182) + 9 narrow sub-themes of 3-4, exact pack size."""
    gen, planner = _Generator(), _Planner()
    planner.release = asyncio.Event()
    # The planner only answers once round 1 is generating: if round 1 waited
    # for the plan, this walk would deadlock (and time out).
    gen.on_call = planner.release.set
    persist = _FakePersistStage()
    ctx = _ctx(30)

    await _run(_walk(gen, planner, persist=persist), ctx)

    assert planner.calls == [("Harry Potter", "en", 9)]  # once per order
    assert planner.kwargs == [{}]  # #236: an adult call carries no band
    assert gen.calls[0]["count"] == 1 and gen.calls[0]["topics"] == WHOLE_TOPIC
    later = gen.calls[1:]
    assert all(len(c["topics"]) == 1 and c["topics"][0] in SUBTHEMES for c in later)
    # One call never asks a sub-theme for more than its quota.
    assert all(c["count"] <= subthemes.MAX_QUOTA for c in later)
    # The #182 ramp is untouched: same batches persisted as without sub-themes.
    assert [len(b) for b in persist.batches] == [1, 2, 4, 8, 8, 7]
    assert len(ctx.questions) == 30
    counts = _counts(ctx)
    assert counts.pop(None) == 1  # round 1's question
    assert dict(counts) == _quotas(ctx)
    assert set(counts.values()) <= {3, 4} and sum(counts.values()) == 29


@pytest.mark.usefixtures("subthemes_on")
async def test_subtheme_calls_keep_the_house_style(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changes 1 and 2 of 203.9 ship together: every per-sub-theme call must
    carry the house-style brief and every sub-theme question both stamps,
    exactly like the whole-topic call, or the blind round would test
    sub-themes without the style that made the corpus fun."""
    from app.generation.prompt_builder import HOUSE_STYLE_VERSION

    monkeypatch.setenv("GEN_HOUSE_STYLE", "1")
    gen = _Generator()
    ctx = _ctx(30)

    await _run(_walk(gen, _Planner()), ctx)

    assert len(gen.calls) > 1
    assert all("## HOUSE STYLE" in c["order_brief"] for c in gen.calls)
    themed = [q for q in ctx.questions if subthemes.stamp_of(q) is not None]
    assert len(themed) == 29
    assert all(
        q.generation_metadata.extra["house_style"] == HOUSE_STYLE_VERSION
        and q.generation_metadata.extra["subtheme"] in SUBTHEMES
        for q in themed
    )


@pytest.mark.usefixtures("subthemes_on")
async def test_dropped_questions_are_owed_again() -> None:
    """Quotas are counted from the stamps of what survived, so a question
    verification drops is regenerated on the SAME sub-theme, and the pack
    still ends at exactly its target."""

    class _DropFirstOfCalls:
        name = "verifying"

        def __init__(self, calls: set[int]) -> None:
            self._calls, self._seen = calls, 0

        async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
            self._seen += 1
            if self._seen in self._calls and ctx.questions:
                ctx.questions = ctx.questions[1:]
            return StageResult()

    gen, planner = _Generator(), _Planner()
    ctx = _ctx(30)

    await _run(_walk(gen, planner, verify=_DropFirstOfCalls({3, 5})), ctx)

    assert len(ctx.questions) == 30
    counts = _counts(ctx)
    assert counts.pop(None) == 1
    assert dict(counts) == _quotas(ctx)


@pytest.mark.usefixtures("subthemes_on")
async def test_retry_resumes_the_stamped_plan_without_replanning() -> None:
    """An ARQ retry must continue the plan the first attempt started: the plan
    rides on the persisted stamps, so the planner is not called again and no
    sub-theme gets more than its quota."""
    plan = subthemes.split_quotas(SUBTHEMES, 29)
    delivered = [_question(1000)]  # round 1, unstamped
    a = [_question(1001 + i) for i in range(plan[0]["quota"])]
    b = [_question(1100 + i) for i in range(2)]
    subthemes.stamp(a, plan[0]["name"], plan)
    subthemes.stamp(b, plan[1]["name"], plan)
    delivered += a + b
    gen, planner = _Generator(), _Planner()
    persist = _FakePersistStage(existing=delivered)
    ctx = _ctx(30)

    await _run(_walk(gen, planner, persist=persist), ctx)

    assert planner.calls == []
    assert ctx.questions[: len(delivered)] == delivered
    assert all(c["topics"] != [plan[0]["name"]] for c in gen.calls)  # A was full
    assert len(ctx.questions) == 30
    counts = _counts(ctx)
    assert counts.pop(None) == 1
    assert dict(counts) == {p["name"]: p["quota"] for p in plan}


@pytest.mark.usefixtures("subthemes_on")
async def test_retry_without_stamps_plans_from_what_was_delivered() -> None:
    """No stamped question yet → re-planning is safe; the quotas only split
    what the delivered, unthemed questions leave of the target."""
    delivered = [_question(2000 + i) for i in range(3)]
    gen, planner = _Generator(), _Planner()
    ctx = _ctx(30)

    await _run(_walk(gen, planner, persist=_FakePersistStage(existing=delivered)), ctx)

    assert len(planner.calls) == 1
    assert len(ctx.questions) == 30
    counts = _counts(ctx)
    unthemed = counts.pop(None)
    assert unthemed + sum(_quotas(ctx).values()) == 30
    assert dict(counts) == _quotas(ctx)


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.parametrize("planner", [_Planner(names=None), _Planner(raises=True)])
async def test_planner_failure_keeps_the_whole_topic(planner: _Planner) -> None:
    """A planner that answers nothing or raises must leave the pack exactly as
    before (whole topic every round) and never fail the order."""
    gen = _Generator()
    ctx = _ctx(30)

    await _run(_walk(gen, planner), ctx)

    assert len(planner.calls) == 1
    assert ctx.subtheme_plan == []
    assert all(c["topics"] == WHOLE_TOPIC for c in gen.calls)
    assert len(ctx.questions) == 30 and _counts(ctx) == Counter({None: 30})


async def test_flag_off_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    """PACK_SUBTHEMES off: a customer order's generation calls are identical
    to a stage built without the customer flag (the pre-#203 construction),
    nothing is planned, embedded or stamped."""
    monkeypatch.delenv("PACK_SUBTHEMES", raising=False)
    runs = []
    for customer_order in (True, False):
        gen, planner, store = _Generator(), _Planner(), _Store()
        ctx = _ctx(30)
        await _run(
            _walk(
                gen,
                planner,
                store=store,
                customer_order=customer_order,
                in_pack_cosine=False,
            ),
            ctx,
        )
        assert planner.calls == [] and store.embedded == []
        assert set(store.query_embeddings) == {None}
        assert ctx.pack_embeddings == {} and _counts(ctx) == Counter({None: 30})
        runs.append(gen.calls)
    assert runs[0] == runs[1]


@pytest.mark.usefixtures("subthemes_on")
async def test_only_the_customer_worker_opts_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """The flag is a prod secret in the Fly app the #202 job also runs in, and
    corpus runs share GenerationStage: only the worker's explicit customer
    flag may turn sub-themes (and the in-pack check) on."""
    from app.orchestrator.offline_stages import build_stages
    from app.worker.tasks import _build_stages as build_worker_stages

    # A non-customer stage never plans, even with the flag on.
    gen, planner = _Generator(), _Planner()
    ctx = _ctx(30)
    await _run(_walk(gen, planner, customer_order=False, in_pack_cosine=False), ctx)
    assert planner.calls == [] and _counts(ctx) == Counter({None: 30})

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-placeholder")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-placeholder")
    offline = next(
        s
        for s in build_stages(persist=False, dedup_store=_Store())
        if isinstance(s, TopUpStage)
    )
    assert offline._generation_stage._customer_order is False
    assert offline._dedup_stage._in_pack_cosine is False
    assert offline._composition_stage._customer_order is False

    worker = next(
        s
        for s in build_worker_stages(
            {
                "generator": object(),
                "fact_verifier": object(),
                "scorer": object(),
                "question_store": _Store(),
                "fact_sourcer": object(),
                "session_factory": object(),
            }
        )
        if isinstance(s, TopUpStage)
    )
    assert worker._generation_stage._customer_order is True
    assert worker._dedup_stage._in_pack_cosine is True
    # Founder 2026-11-18: no per-topic cap on a customer pack.
    assert worker._composition_stage._customer_order is True


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.parametrize("in_pack_cosine", [True, False])
async def test_in_pack_cosine_drops_a_paraphrase_from_an_earlier_round(
    in_pack_cosine: bool,
) -> None:
    """Round 3 paraphrases round 1's question with almost no shared words:
    word-overlap dedup lets it through (the `False` arm proves it), only the
    in-pack cosine against the pack's earlier rounds catches it."""
    original = ("Which house does Harry Potter belong to?", "Gryffindor")
    paraphrase = ("Harry ends up sorted into what Hogwarts house?", "Gryffindor")
    base = [random.Random(1).gauss(0, 1) for _ in range(256)]
    store = _Store(
        {original[0]: base, paraphrase[0]: [x + 0.05 for x in base]}
    )
    # Call 1 = round 1; calls 2.. are sub-theme calls of later rounds.
    gen = _Generator(scripted={1: [original], 3: [paraphrase]})
    ctx = _ctx(30)

    await _run(_walk(gen, _Planner(), store=store, in_pack_cosine=in_pack_cosine), ctx)

    texts = [q.question for q in ctx.questions]
    assert original[0] in texts
    assert (paraphrase[0] in texts) is not in_pack_cosine
    assert len(ctx.questions) == 30  # the dropped one is regenerated
    if in_pack_cosine:
        # Kept in memory across rounds: no text is embedded twice, and the
        # corpus lookup reuses the same vector instead of embedding again.
        assert len(store.embedded) == len(set(store.embedded))
        assert None not in store.query_embeddings


async def test_in_pack_cosine_catches_batchmates_but_never_a_delivered_question() -> None:
    """Concurrent sub-theme calls land in one batch; the later paraphrase is
    dropped. A question already persisted (#182 locked prefix) may be
    mid-play and is never dropped, even when it collides."""
    base = [random.Random(2).gauss(0, 1) for _ in range(256)]
    a = _question(1, "Which house does Harry Potter belong to?", "Gryffindor")
    b = _question(2, "Harry ends up sorted into what Hogwarts house?", "Gryffindor")
    store = _Store({a.question: base, b.question: [x + 0.05 for x in base]})
    dedup = DedupStage(store, None, in_pack_cosine=True)

    ctx = _ctx(2)
    ctx.questions = [a, b]
    result = await dedup.run(ctx, _CountingSink())
    assert [q.id for q in ctx.questions] == ["q_1"]
    assert result.info["drop_reasons"]["in_pack_cosine"] == 1

    ctx = _ctx(2)
    ctx.questions, ctx.locked_count = [a, b], 2
    await dedup.run(ctx, _CountingSink())
    assert [q.id for q in ctx.questions] == ["q_1", "q_2"]


@pytest.mark.parametrize("target", range(7, 31))
def test_quota_split_is_three_to_four_and_sums_to_the_budget(target: int) -> None:
    """For every pack size from 7 up, the planner's `ceil(target/3.5)`
    sub-themes split `target - 1` (round 1's question) into 3-4 each with
    nothing left over. (At 6 the budget 5 cannot be split into 3-4s; the
    rest is generated on the whole topic, see `allocate`.)"""
    names = SUBTHEMES * 4
    plan = subthemes.split_quotas(names[: subthemes.subtheme_count(target)], target - 1)
    quotas = [p["quota"] for p in plan]
    assert sum(quotas) == target - 1
    assert set(quotas) <= {3, 4}


def test_allocate_takes_the_largest_remaining_quota_first() -> None:
    plan = [{"name": "A", "quota": 3}, {"name": "B", "quota": 4}, {"name": "C", "quota": 4}]
    done = [_question(1)]
    subthemes.stamp(done, "B", plan)
    # B owes 3, C owes 4 → C first; anything beyond the plan is whole-topic.
    assert subthemes.allocate(plan, done, 5) == [("C", 4), ("A", 1)]
    assert subthemes.allocate(plan, done, 12) == [("C", 4), ("A", 3), ("B", 3), (None, 2)]


# --- #236: a child-band pack spreads over many small sub-themes ----------------
# Second trial 2026-11-17: "Harry Potter through the real world: owls, potion
# chemistry, real models for creatures and places" (10-12, 4 questions) came
# back 3 of 4 about owls. The adult 3-4 shape gave the 3 questions after
# round 1 to ONE sub-theme, the first angle the request named. The kids
# prompt's rule is that no two questions feel like siblings.

ANGLES = ["owls", "potion chemistry", "real models for creatures", "filming places"]


@pytest.fixture
def kids_check_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import kids_check

    async def keep_all(questions, band):
        return questions, {"length": 0, "theme": 0}

    monkeypatch.setattr(kids_check, "filter_questions", keep_all)


@pytest.mark.usefixtures("subthemes_on", "kids_check_passes")
async def test_small_child_pack_gives_every_named_angle_its_own_question() -> None:
    gen, planner = _Generator(), _Planner(names=ANGLES)
    ctx = _ctx(4, audience="kids_10_12")

    await _run(_walk(gen, planner), ctx)

    # Three sub-themes for the three questions after round 1, and the
    # planner is told the band.
    assert planner.calls == [("Harry Potter", "en", 3)]
    assert planner.kwargs == [{"audience": "kids_10_12"}]
    assert len(ctx.questions) == 4
    counts = _counts(ctx)
    assert counts.pop(None) == 1  # round 1, whole topic
    assert counts == {"owls": 1, "potion chemistry": 1, "real models for creatures": 1}


@pytest.mark.usefixtures("subthemes_on", "kids_check_passes")
async def test_child_pack_never_puts_more_than_two_questions_on_one_subtheme() -> None:
    gen, planner = _Generator(), _Planner()
    ctx = _ctx(10, audience="kids_7_9")

    await _run(_walk(gen, planner), ctx)

    assert planner.calls == [("Harry Potter", "en", 7)]  # ceil(10 / 1.5)
    assert len(ctx.questions) == 10
    counts = _counts(ctx)
    assert counts.pop(None) == 1
    assert sum(counts.values()) == 9 and max(counts.values()) <= 2
    assert all(c["count"] <= subthemes.CHILD_MAX_QUOTA for c in gen.calls[1:])


@pytest.mark.parametrize("target", range(4, 31))
def test_child_quota_split_is_one_to_two_and_sums_to_the_budget(target: int) -> None:
    band = "kids_4_6"
    names = (SUBTHEMES * 4)[: subthemes.subtheme_count(target, band)]
    quotas = [p["quota"] for p in subthemes.split_quotas(names, target - 1, band)]
    assert sum(quotas) == target - 1
    assert set(quotas) <= {1, 2}


# ── #228 228.2 — deepening inside the request ────────────────────────────────
# Intent: a narrow topic runs dry on its first sub-themes; asking them again
# buys the same losses. The pack must move to new angles, and only to angles
# the planner's scope check let through, because the player pays for the topic.

DEEPER = [f"new angle {c}" for c in "KLMNOPQRSTUV"]


class _DryThemesGate:
    """Verification that lets nothing from the original sub-themes through."""

    name = "verifying"

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        ctx.questions = [
            q for q in ctx.questions if subthemes.stamp_of(q) not in SUBTHEMES
        ]
        return StageResult()


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.asyncio
async def test_dry_subthemes_are_replaced_by_new_angles_and_the_pack_is_full() -> None:
    gen, planner, ctx = _Generator(), _Planner(), _ctx()
    planner.angles = DEEPER

    result = await _run(
        _walk(gen, planner, verify=_DryThemesGate(), deepen=True, max_rounds=8), ctx
    )

    assert len(ctx.questions) == 30
    from_new = sum(n for name, n in _counts(ctx).items() if name in DEEPER)
    assert from_new > 0
    assert result.info["from_deepening"] == from_new
    # The planner is told what to avoid: every used sub-theme and the pack.
    _, tried, accepted = planner.deepened[0]
    assert set(tried) == set(SUBTHEMES)
    assert accepted
    # A paid order may not keep buying planner calls.
    assert len(planner.deepened) <= subthemes.MAX_DEEPENINGS


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.asyncio
async def test_deepening_keeps_untried_subthemes_and_retires_tried_ones() -> None:
    ctx = _ctx()
    ctx.questions = [_question(i) for i in range(1, 4)]
    ctx.subtheme_plan = [
        {"name": "dry", "quota": 4},
        {"name": "untried", "quota": 4},
    ]
    subthemes.stamp(ctx.questions[:1], "dry", ctx.subtheme_plan)
    ctx.subthemes_tried = {"dry"}
    ctx.deepen_requested = True
    ctx.target_count = 8
    planner = _Planner()
    planner.angles = ["DRY", *DEEPER]  # a retired sub-theme must not come back

    calls = await subthemes.round_calls(ctx, planner, "Harry Potter")

    assert _quotas(ctx)["dry"] == 1  # what it delivered, nothing more owed
    assert _quotas(ctx)["untried"] == 4
    assert "DRY" not in _quotas(ctx)
    assert all(name != "dry" for name, _ in calls)
    assert sum(n for _, n in calls) == 8
    assert (None, 8) not in calls


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.asyncio
@pytest.mark.parametrize("angles", [None, []])
async def test_no_confirmed_angle_leaves_the_plan_alone(angles) -> None:
    """Nothing inside the request left to add: the pack goes on as before
    rather than drifting to a topic the player did not order."""
    ctx = _ctx()
    ctx.questions = [_question(1)]
    plan = [{"name": "dry", "quota": 4}]
    ctx.subtheme_plan = plan
    ctx.subthemes_tried = {"dry"}
    ctx.deepen_requested = True
    planner = _Planner()
    planner.angles = angles

    await subthemes.round_calls(ctx, planner, "Harry Potter")

    assert ctx.subtheme_plan == plan


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.asyncio
async def test_slow_or_broken_deepening_never_fails_the_order(monkeypatch) -> None:
    monkeypatch.setattr(subthemes, "DEEPEN_TIMEOUT_S", 0.01)
    planner = _Planner()
    held = asyncio.Event()

    async def _never(*args, **kwargs):
        await held.wait()

    planner.propose_angles = _never  # type: ignore[method-assign]
    ctx = _ctx()

    # Half the 8-question rounds are lost, enough to ask for new angles.
    stage = _walk(
        _Generator(), planner, verify=_FakeDropStage("verifying", 5),
        deepen=True, max_rounds=10,
    )
    result = await _run(stage, ctx)

    assert result.info["deepenings"] in range(1, subthemes.MAX_DEEPENINGS + 1)
    assert result.info["from_deepening"] == 0
    assert len(ctx.questions) >= 24


@pytest.mark.usefixtures("subthemes_on")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("deepen", "verify"),
    [(False, _DryThemesGate()), (True, _FakeDropStage("verifying", 0))],
)
async def test_no_deepening_when_off_or_when_the_yield_is_good(deepen, verify) -> None:
    planner, ctx = _Planner(), _ctx()
    planner.angles = DEEPER
    try:
        await _run(_walk(_Generator(), planner, verify=verify, deepen=deepen), ctx)
    except ValueError:
        assert not deepen  # today's outcome of a dry topic: below the floor
    assert not hasattr(planner, "deepened")


def test_a_retry_resumes_the_deepened_plan() -> None:
    old, new = [{"name": "dry", "quota": 4}], [{"name": "new angle", "quota": 3}]
    first, later = _question(1), _question(2)
    subthemes.stamp([first], "dry", old)
    subthemes.stamp([later], "new angle", new)
    assert subthemes.restore_plan([first, later]) == new


@pytest.mark.parametrize("on", [False, True])
def test_worker_uses_the_new_steps_only_when_switched_on(monkeypatch, on) -> None:
    """#228: both steps wait for the five-topic trial, so merging or deploying
    the code alone must not change what paying players get."""
    from app.orchestrator.stages.library_fill import LibraryFill
    from app.worker.tasks import _build_stages as build_worker_stages

    for name in ("PACK_DEEPEN", "PACK_LIBRARY_FILL"):
        monkeypatch.setenv(name, "1") if on else monkeypatch.delenv(name, raising=False)
    keys = ("generator", "fact_verifier", "scorer", "fact_sourcer", "session_factory")
    ctx = {k: object() for k in keys} | {"question_store": _Store()}
    walk = next(s for s in build_worker_stages(ctx) if isinstance(s, TopUpStage))

    assert walk._deepen is on
    assert isinstance(walk._library_fill, LibraryFill) is on
