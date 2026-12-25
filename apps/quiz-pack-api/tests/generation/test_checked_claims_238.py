"""#238 — checked-claims rule (``GEN_CHECKED_CLAIMS``, on by default).

Why: the 2026-12 subscription fact-check pulled 746 of 4,207 approved
questions, 550 of them for a claim in the explanation while the answer was
right. The rule tells the writer to keep the explanation to what it is sure
of. The founder switched it on for all new questions on 2026-12-20 after the
comparison run (13 of 99 pulled without it, 6 of 99 with it); a run with
nothing set must get it, and ``GEN_CHECKED_CLAIMS=0`` must give back the old
prompt exactly.
"""

from __future__ import annotations

import pytest

from app.generation.advanced_generator import (
    _CHECKED_CLAIMS_SECTION,
    _PLAIN_STEM_SECTION,
)

from .test_plain_stem_261 import _PATHS, _build, gen  # noqa: F401

pytestmark = pytest.mark.usefixtures("_key")


@pytest.fixture
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")


@pytest.mark.parametrize("label,kw,version", _PATHS, ids=[p[0] for p in _PATHS])
def test_on_by_default_appends_rule_last_and_zero_switches_it_off(
    gen, monkeypatch, label, kw, version
):
    # Nothing set = the rule is in: a local or subscription run that forgets
    # the variable must not silently write the old, more error-prone way.
    monkeypatch.delenv("GEN_CHECKED_CLAIMS", raising=False)
    on, on_version, *_ = _build(gen, **kw)
    # The off-switch leaves every prompt exactly as it was before the rule.
    monkeypatch.setenv("GEN_CHECKED_CLAIMS", "0")
    off, off_version, *_ = _build(gen, **kw)

    assert off_version == on_version == version
    assert "CHECKED CLAIMS RULE" not in off
    # Last, after the plain-question rule, so it outranks the "payoff"
    # wording for explanations higher up.
    assert on == off + _CHECKED_CLAIMS_SECTION
    assert off.endswith(_PLAIN_STEM_SECTION)
    # The parts that answer the audit findings: side details, superlatives,
    # changing figures, and nothing added in other languages.
    for needle in (
        "as sure of as of the answer itself",
        'No "first", "only"',
        "No figures that change",
        "language other than English",
    ):
        assert needle in on


def test_rule_also_covers_kids_and_open_puzzles(gen, monkeypatch):
    # Unlike the plain-question rule, a wrong side fact is wrong for every
    # audience and shape, so no prompt path is exempt.
    monkeypatch.delenv("GEN_CHECKED_CLAIMS", raising=False)
    kids, *_ = _build(gen, band="kids_7_9")
    assert kids.endswith(_CHECKED_CLAIMS_SECTION)
    if gen.open_prompt_builder is not None:
        open_prompt, *_ = _build(gen, open_shape=True)
        assert open_prompt.endswith(_CHECKED_CLAIMS_SECTION)
