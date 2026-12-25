"""Model half of shortening (#261 — plain, direct questions).

Two calls per batch of texts, each in a fresh context with its own prompt:

1. `rewrite_batch` (`prompts/question_shorten.md`): the shortened question,
   the explanation (with any dropped fact moved into it), or `cannot_shorten`
   with a reason. The deterministic post-checks (`shorten.post_check_reasons`)
   run on every `ok` reply before anything else sees it.
2. `verify_batch` (`prompts/question_shorten_verify.md`): an independent
   editor judges each surviving rewrite (same fact, same single answer,
   unambiguous, no giveaway, no new fact, natural) -> pass / fail + reason.

Subscription only: the default model is `session:opus` (`claude -p` on the
Claude subscription, never a billed API); user-facing text is Opus at minimum.
A batch whose reply cannot be parsed leaves its items in `error`, so the next
run retries them; one bad batch never stops the run.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage
from quiz_shared.llm import factory

from app.corpus import shorten as sh

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "session:opus"
PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
REWRITE_PROMPT = PROMPTS / "question_shorten.md"
VERIFY_PROMPT = PROMPTS / "question_shorten_verify.md"
LANGUAGE_NAMES = {"en": "English", "sk": "Slovak", "cs": "Czech", "uk": "Ukrainian"}
VERIFY_CHECKS = (
    "same_fact", "same_single_answer", "unambiguous", "no_giveaway", "no_new_fact", "natural",
)


def _rewrite_payload(i: int, item: Mapping[str, Any]) -> dict[str, Any]:
    out = {
        "index": i,
        "language": item["lang"],
        "type": item.get("type") or "text",
        "question": item["question"],
        "correct_answer": item.get("correct_answer"),
        "alternative_answers": item.get("alternative_answers") or [],
        "options": item.get("possible_answers"),
        "explanation": item.get("explanation") or "",
        "source_excerpt": item.get("source_excerpt") or "",
    }
    if item.get("previous_attempt"):
        out["previous_attempt"] = item["previous_attempt"]
    if item["kind"] == "translation":
        out["english_reference"] = {
            "question": item.get("src_question"),
            "explanation": item.get("src_explanation"),
        }
    return out


def _verify_payload(i: int, item: Mapping[str, Any]) -> dict[str, Any]:
    new = item["rewrite"]
    return {
        "index": i,
        "language": LANGUAGE_NAMES.get(item["lang"], item["lang"]),
        "correct_answer": item.get("correct_answer"),
        "alternative_answers": item.get("alternative_answers") or [],
        "options": item.get("possible_answers"),
        "source_excerpt": item.get("source_excerpt") or "",
        "original_question": item["question"],
        "original_explanation": item.get("explanation") or "",
        "shortened_question": new["question"],
        "new_explanation": new["explanation"],
    }


def build_prompt(path: Path, payloads: Sequence[dict], **fields: str) -> str:
    # `replace`, not `format`: the prompts carry literal JSON braces.
    prompt = path.read_text(encoding="utf-8")
    for name, value in fields.items():
        prompt = prompt.replace("{" + name + "}", value)
    return prompt.replace("{items}", json.dumps(list(payloads), ensure_ascii=False, indent=1))


def structure_rule() -> str:
    """The sk/cs/uk question-structure rule the translator already follows
    (one source: `translate.QUESTION_STRUCTURE_RULE`), so a shortened native
    question is held to the same rule as a translated one."""
    from scripts.translation_runner.translate import QUESTION_STRUCTURE_RULE

    return QUESTION_STRUCTURE_RULE.format(language="Slovak, Czech or Ukrainian")


def _previous_attempt(item: Mapping[str, Any]) -> dict[str, Any] | None:
    """What the last version was rejected for: the editor's reason, or the
    native proofreader's findings when the language gate held it at apply."""
    new = item.get("rewrite")
    if not new:
        return None
    if item["state"] in sh.RETRYABLE:
        return {"question": new["question"], "rejected_because": item.get("reason")}
    if str(item.get("gate_reason") or "").startswith(sh.LANGUAGE_HOLD):
        language = (item.get("gate_record") or {}).get("language") or {}
        return {"question": new["question"], "explanation": new["explanation"],
                "rejected_because": "native proofreader: "
                + "; ".join(language.get("findings") or ["language"])}
    return None


def parse_items(reply: str) -> dict[int, dict]:
    """`{"items": [...]}` -> index -> item; raises on anything else."""
    cleaned = reply.strip()
    data = json.loads(cleaned[cleaned.find("{") : cleaned.rfind("}") + 1])
    return {int(x["index"]): x for x in data["items"]}


class Shortener:
    """Runs the two calls; `usage` sums the token counts the transport reports."""

    def __init__(self, model: str = DEFAULT_MODEL, chat: Any = None) -> None:
        self.model = model
        self._chat = chat or factory.chat_openai(model, max_tokens=8000)
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    async def _ask(self, prompt: str) -> dict[int, dict]:
        response = await self._chat.ainvoke([HumanMessage(content=prompt)])
        self.usage["calls"] += 1
        meta = getattr(response, "usage_metadata", None) or {}
        self.usage["input_tokens"] += int(meta.get("input_tokens") or 0)
        self.usage["output_tokens"] += int(meta.get("output_tokens") or 0)
        return parse_items(factory.message_text(response))

    async def rewrite_batch(self, items: list[dict[str, Any]]) -> None:
        """Rewrite, post-check and verify `items` in place (sets `state`)."""
        stamp = {"model": self.model, "prompt_version": sh.PROMPT_VERSION,
                 "at": datetime.now(UTC).isoformat()}
        for it in items:
            if it["state"] == sh.VERIFIED:  # a redo: an older retry's reason is moot
                it.pop("previous_attempt", None)
            if (previous := _previous_attempt(it)) is not None:
                it["previous_attempt"] = previous
            # A redo drops the old apply outcome too: the new text gets its own gates.
            for stale in ("rewrite", "verify", "reason", "apply", "gate_record", "gate_reason"):
                it.pop(stale, None)
            it["attempts"] = it.get("attempts", 0) + 1
        try:
            replies = await self._ask(build_prompt(
                REWRITE_PROMPT, [_rewrite_payload(i, it) for i, it in enumerate(items, 1)],
                structure_rule=structure_rule()))
        except Exception as exc:  # noqa: BLE001 — call boundary: retried next run
            logger.warning("shorten: rewrite batch failed: %s", exc)
            for it in items:
                it.update(state=sh.ERROR, error=f"rewrite: {str(exc)[:200]}")
            return
        to_verify = []
        for i, it in enumerate(items, 1):
            reply = replies.get(i)
            it.pop("error", None)
            if reply is None:
                it.update(state=sh.ERROR, error="rewrite: no reply for this item")
                continue
            if reply.get("status") == "cannot_shorten":
                it.update(state=sh.CANNOT, reason=reply.get("reason") or "", rewrite_meta=stamp)
                continue
            it["rewrite"] = {
                "question": (reply.get("question") or "").strip(),
                "explanation": (reply.get("explanation") or it.get("explanation") or "").strip(),
                "form": reply.get("form"),
                "correct_answer": reply.get("correct_answer"),
            }
            it["rewrite_meta"] = stamp
            reasons = sh.post_check_reasons(it, it["rewrite"])
            if reasons:
                it.update(state=sh.POSTCHECK_FAILED, reason="; ".join(reasons))
            else:
                to_verify.append(it)
        if to_verify:
            await self.verify_batch(to_verify)

    async def verify_batch(self, items: list[dict[str, Any]]) -> None:
        names = sorted({LANGUAGE_NAMES.get(it["lang"], it["lang"]) for it in items})
        try:
            replies = await self._ask(build_prompt(
                VERIFY_PROMPT, [_verify_payload(i, it) for i, it in enumerate(items, 1)],
                languages="/".join(names)))
        except Exception as exc:  # noqa: BLE001 — call boundary: retried next run
            logger.warning("shorten: verify batch failed: %s", exc)
            for it in items:
                it.update(state=sh.ERROR, error=f"verify: {str(exc)[:200]}")
            return
        for i, it in enumerate(items, 1):
            reply = replies.get(i)
            if reply is None:
                it.update(state=sh.ERROR, error="verify: no reply for this item")
                continue
            checks = {k: reply.get(k) is True for k in VERIFY_CHECKS}
            passed = reply.get("verdict") == "pass" and all(checks.values())
            it["verify"] = {**checks, "verdict": "pass" if passed else "fail",
                            "reason": reply.get("reason") or "", "model": self.model}
            if passed:
                it["state"] = sh.VERIFIED
            else:
                failed = [k for k, ok in checks.items() if not ok]
                it.update(state=sh.VERIFY_FAILED,
                          reason=reply.get("reason") or ",".join(failed) or "verdict fail")
