"""#258 report script: why these tests.

The go/no-go on replacing OpenAI with Scribe rests on these numbers, so the
statistics are pinned to hand-computed values; verdict filling must spend LLM
calls only where the two texts really differ and must be safe to rerun; and the
report lives in a public repo, so it must never print a transcript (#193).
"""

from __future__ import annotations

import os
import sys
from types import SimpleNamespace as NS

os.environ.setdefault("OPENAI_API_KEY", "sk-test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import pytest
import stt_shadow_report as rpt
from app.db.models import SttShadowPair
from sqlalchemy import select
from stt_shadow_stats import mcnemar_exact, paired_diff_ci, percentile, readiness


# ── statistics, fixed values (computed by hand) ─────────────────────────────
def test_mcnemar_exact_known_values():
    # n=12, k=2: 2 * (1 + 12 + 66) / 4096
    assert mcnemar_exact(10, 2) == pytest.approx(0.038574, abs=1e-6)
    assert mcnemar_exact(5, 5) == 1.0  # a tie is no evidence
    assert mcnemar_exact(0, 0) == 1.0  # no discordant pairs: nothing to test


def test_paired_ci_known_values():
    # b=10, c=2, n=100: d=.08, se=sqrt(12-64/100)/100
    d, lo, hi = paired_diff_ci(10, 2, 100)
    assert (d, lo, hi) == pytest.approx((0.08, 0.01394, 0.14606), abs=1e-4)
    assert paired_diff_ci(0, 0, 0) is None


def test_percentile_nearest_rank():
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([], 0.5) is None


def _ready(**over):
    base = {"n": 1000, "sk": 300, "en": 300, "discordant": 30, "lead_upper": 0.019,
                "scribe_empty_rate": 0.02, "openai_empty_rate": 0.02}  # fmt: skip
    base.update(over)
    return readiness(**base)


def test_readiness_needs_every_threshold():
    assert _ready()["ready"]
    for over in ({"n": 999}, {"sk": 299}, {"en": 299}, {"discordant": 29},
                 {"lead_upper": 0.02}, {"lead_upper": None},
                 {"scribe_empty_rate": 0.03}):  # fmt: skip
        assert not _ready(**over)["ready"], over


# ── fill-verdicts ───────────────────────────────────────────────────────────
class _Evaluator:
    def __init__(self, result="correct"):
        self.calls = []
        self.result = result

    async def evaluate(self, user_answer, question, question_text=""):
        self.calls.append(user_answer)
        return self.result, 1.0


async def _load(qid, lang):
    return NS(question="Which planet is the largest?")


def _row(**over):
    values = {"session_id": "s", "user_id": "u1", "question_id": "q", "language": "en",
                  "build_channel": "testflight", "openai_text": "Jupiter", "openai_empty": False,
                  "openai_correct": True, "scribe_model": "scribe_v3", "scribe_source": "shadow",
                  "scribe_status": "ok", "scribe_text": "Jupiter", "scribe_empty": False}  # fmt: skip
    values.update(over)
    return SttShadowPair(**values)


async def _store(db, *rows):
    async with db() as s:
        s.add_all(rows)
        await s.commit()


async def _all(db):
    async with db() as s:
        return list((await s.execute(select(SttShadowPair))).scalars())


@pytest.mark.asyncio
async def test_fill_verdicts_paths_and_idempotence(db_sessionmaker):
    await _store(
        db_sessionmaker,
        _row(scribe_status="empty", scribe_text="", scribe_empty=True),
        _row(
            scribe_text="  JUPITER! ", openai_correct=False
        ),  # same text, verdict copied
        _row(scribe_text="Jupitor", openai_correct=False),  # differs: judged once
        _row(openai_text=None, scribe_text=None),  # cleared by retention
    )
    ev = _Evaluator("correct")

    stats = await rpt.fill_verdicts(db_sessionmaker, ev, _load)

    assert ev.calls == ["Jupitor"], "the evaluator runs only where the texts differ"
    assert (
        stats["empty"],
        stats["same_text"],
        stats["evaluator"],
        stats["cleared"],
    ) == (1, 1, 1, 1)
    by_judge = {r.scribe_judge: r.scribe_correct for r in await _all(db_sessionmaker)}
    assert by_judge == {
        "empty": False,
        "same_text": False,
        "evaluator": True,
        None: None,
    }

    again = await rpt.fill_verdicts(db_sessionmaker, ev, _load)
    assert len(ev.calls) == 1 and again.get("llm_calls", 0) == 0, (
        "a rerun spends nothing"
    )


@pytest.mark.asyncio
async def test_fill_verdicts_dry_run_writes_nothing(db_sessionmaker):
    await _store(db_sessionmaker, _row(scribe_text="Jupitor"))
    ev = _Evaluator()
    stats = await rpt.fill_verdicts(db_sessionmaker, ev, _load, dry_run=True)
    assert ev.calls == [] and stats["llm_calls"] == 1
    assert (await _all(db_sessionmaker))[0].scribe_correct is None


# ── report ──────────────────────────────────────────────────────────────────
SECRET = "Zanzibarquokka"


def _rep(lang, user, o, s, **over):
    return NS(scribe_source="shadow", scribe_status="ok", language=lang, user_id=user,
              openai_correct=o, scribe_correct=s, openai_empty=False, scribe_empty=False,
              openai_ms=900, scribe_ms=1200, **over)  # fmt: skip


def test_report_counts_cells_per_language_and_user_share():
    rows = ([_rep("sk", "a", True, True)] * 3 + [_rep("sk", "a", True, False)]
            + [_rep("en", "b", False, True)] + [_rep("en", "b", False, False)]
            + [NS(**{**_rep("en", "c", None, None).__dict__, "scribe_source": "fallback"})])  # fmt: skip
    rep = rpt.build_report(rows)
    p = rep["paired"]
    assert (p["n"], p["both"], p["only_openai"], p["only_scribe"], p["neither"]) == (
        6,
        3,
        1,
        1,
        1,
    )
    assert rep["by_language"]["sk"]["n"] == 4 and rep["by_language"]["en"]["n"] == 2
    assert rep["users"] == {"distinct": 2, "largest_share_pct": 66.7}, (
        "fallback rows are not paired"
    )
    assert not rep["readiness"]["ready"]


def test_report_output_has_no_transcript_text():
    row = _rep("sk", "a", True, False)
    row.openai_text = row.scribe_text = SECRET  # even if a caller hands texts in
    text = rpt.format_report(rpt.build_report([row]))
    assert SECRET not in text and "decision readiness" in text.lower()


@pytest.mark.asyncio
async def test_load_rows_never_selects_texts(db_sessionmaker):
    await _store(db_sessionmaker, _row(openai_text=SECRET, scribe_text=SECRET))
    [row] = await rpt.load_rows(db_sessionmaker, None)
    assert "openai_text" not in row._fields and "scribe_text" not in row._fields
