"""Tests for `scripts/factcheck_recheck_subscription.py` (#238 offline recheck).

Why: the run takes hours over thousands of questions on a subscription, so
(1) resume must never re-pay a done id, (2) one dead call must not stop the
run or masquerade as a pass, (3) the script must be unable to spend money.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from app.verification.source_fetch import FetchedSource

from scripts import factcheck_recheck_subscription as rc


class StubVerifier:
    def __init__(self, reply=None, raises=False):
        self.reply, self.raises, self.calls = reply, raises, 0

    def _available(self):
        return True

    async def _call(self, prompt, max_tokens):
        self.calls += 1
        if self.raises:
            raise RuntimeError("claude -p timed out")
        return self.reply, 0.0


async def _fetch(url):
    return FetchedSource(url, "ok", text="Paris is the capital of France.")


OK = json.dumps({
    "claims": [{"field": "answer", "claim": "Paris", "kind": "checkable", "status": "supported"}],
    "confidence": 0.8, "answer_correct": True, "explanation_vs_excerpt": "consistent",
})


def _q(i):
    return {"id": f"q{i}", "question": "Capital of France?", "correct_answer": "Paris",
            "language": "en", "category": "geo", "source_url": "https://x.test"}


def test_resume_skips_done_ids(tmp_path):
    inp, out = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    inp.write_text("\n".join(json.dumps(_q(i)) for i in range(4)))
    out.write_text(json.dumps({"id": "q0"}) + "\n" + json.dumps({"id": "q1"}) + "\n")
    todo = rc.read_input(inp, None, rc.done_ids(out))
    assert [q["id"] for q in todo] == ["q2", "q3"]
    v = StubVerifier(OK)
    asyncio.run(rc.run(todo, out, v, "session:opus", 3, fetch=_fetch))
    assert v.calls == 2
    rows = [json.loads(ln) for ln in out.open()]
    assert {r["id"] for r in rows} == {"q0", "q1", "q2", "q3"}
    # a pass at confidence 0.8 stays a pass: the 0.9 bar is the reader's call
    assert [r["verdict"] for r in rows if r["id"] == "q2"] == ["pass"]


def test_raising_verifier_is_unchecked_and_run_continues(tmp_path):
    out = tmp_path / "out.jsonl"
    recs = asyncio.run(rc.run([_q(1), _q(2)], out, StubVerifier(raises=True), "session:opus", 3, fetch=_fetch))
    assert [r["verdict"] for r in recs] == ["unchecked", "unchecked"]
    assert recs[0]["hold_reasons"]
    assert len(out.read_text().splitlines()) == 2


def test_non_session_model_refused():
    for m in ("gpt-5-mini", "claude-opus-4", "openrouter/x"):
        with pytest.raises(SystemExit):
            rc.require_session_model(m)
    rc.require_session_model("session:opus")
