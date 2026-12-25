"""Redo of shortened sk/cs texts after the language fix (#261 — plain, direct questions).

WHY: the first production apply held 7 of 21 Slovak/Czech shortenings at the
native language gate, mostly for errors in the explanation or the answer's
case that the old prompt told the model to copy "character for character".
The fixed prompt can only help texts that are rewritten again, so the tool must
(1) re-run exactly the verified texts that are not in the database yet, plus the
ones the language gate held, and never a written text or a real fact-check
verdict; (2) tell the model what the proofreader objected to; (3) give the new
text its own gate run; (4) put the translator's question-structure rule into
the prompt, so a native question is held to the same rule as a translation.
Model and database are faked (no network, no cost).
"""

from __future__ import annotations

from app.corpus import shorten as sh
from app.corpus import shorten_apply as sa
from app.corpus.shorten_llm import Shortener
from scripts.translation_runner.translate import QUESTION_STRUCTURE_RULE

from tests.corpus.test_shorten_questions_261 import _Chat, _item, _rewrite

LANGUAGE_HOLD_RECORD = {"language": {"status": "fail", "findings": [
    "explanation: grammar “než by sa vrátil k moci”"]}}


def _verified(**kw) -> dict:
    kw.setdefault("rewrite_meta", {"prompt_version": "shorten-2026-12-13b"})
    return _item(lang="sk", state=sh.VERIFIED, attempts=1,
                 rewrite=_rewrite("Akú zeleninu pestoval Dioklecián?"), **kw)


def test_redo_takes_unwritten_and_language_held_texts_only() -> None:
    """A text already written (approved) or held by a real fact-check verdict
    must never be rewritten behind the gates' back; unwritten ones may."""
    unwritten = _verified()
    dry = _verified(apply=sa.WOULD_GATE)
    language_held = _verified(apply=sa.GATE_HOLD, gate_reason="gates_v2=language_fail")
    written = _verified(apply=sa.APPLIED)
    fact_held = _verified(apply=sa.GATE_HOLD, gate_reason="gates_v2=factcheck_fail")
    changed = _verified(apply=sa.CHANGED)
    assert all(sh.wants_rewrite(i, redo_verified=True) for i in (unwritten, dry, language_held))
    assert not any(sh.wants_rewrite(i, redo_verified=True)
                   for i in (written, fact_held, changed))
    assert not sh.wants_rewrite(unwritten)  # only on request
    current = _verified(apply=sa.GATE_HOLD, gate_reason="gates_v2=language_fail",
                        rewrite_meta={"prompt_version": sh.PROMPT_VERSION})
    assert not sh.wants_rewrite(current, redo_verified=True)  # one try per prompt version
    assert sh.LANGUAGE_HOLD.startswith("gates_v2=") and sa.WOULD_GATE == "would_gate"


async def test_language_held_redo_tells_the_model_the_findings_and_regates() -> None:
    """The proofreader's findings go to the model as the rejection reason, and
    the old gate outcome is dropped so apply gates the NEW text."""
    item = _verified(apply=sa.GATE_HOLD, gate_reason="gates_v2=language_fail",
                     gate_record=LANGUAGE_HOLD_RECORD,
                     previous_attempt={"question": "stale", "rejected_because": "old retry"})
    chat = _Chat({"items": [{"index": 1, "status": "cannot_shorten", "reason": "story"}]})
    await Shortener(chat=chat).rewrite_batch([item])
    assert "než by sa vrátil k moci" in chat.prompts[0]
    assert "old retry" not in chat.prompts[0]
    assert not {"apply", "gate_record", "gate_reason"} & item.keys()
    assert item["previous_attempt"]["rejected_because"].startswith("native proofreader")


async def test_unwritten_redo_sends_no_stale_rejection() -> None:
    """A clean verified text has nothing to fix but the new prompt: no
    leftover reason from an earlier retry may steer the rewrite."""
    item = _verified(previous_attempt={"question": "x", "rejected_because": "old retry"})
    chat = _Chat({"items": [{"index": 1, "status": "cannot_shorten", "reason": "story"}]})
    await Shortener(chat=chat).rewrite_batch([item])
    assert "old retry" not in chat.prompts[0] and "previous_attempt" not in item


async def test_rewrite_prompt_carries_the_translators_structure_rule() -> None:
    """One rule for sk/cs/uk questions, whether translated or shortened."""
    chat = _Chat({"items": [{"index": 1, "status": "cannot_shorten", "reason": "story"}]})
    await Shortener(chat=chat).rewrite_batch([_item(lang="cs")])
    rule = QUESTION_STRUCTURE_RULE.format(language="Slovak, Czech or Ukrainian")
    assert rule in chat.prompts[0] and "{structure_rule}" not in chat.prompts[0]
