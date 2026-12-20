"""Explanation repair for gates-v2 (#238 — question QA gates).

Founder 2026-12-20: a question whose question and answer are right must not be
lost to one disputed sentence in its explanation. The 2026-12 subscription
fact-check pulled 746 of 4,207 approved questions, 550 of them for a claim in
the explanation alone.

When the whole-question fact-check fails ONLY on explanation claims, the
disputed claims are taken out of the explanation (a sentence that carries
nothing else is dropped) and the question goes through the checks again with
the new text (`repair_and_recheck`, called by `QaGates.check`); the original
text is put back whenever the repaired one does not pass.

The rewrite may only remove. A reply that is empty, unchanged or longer than
the original is refused, so the repair can never bring in a new claim that
the re-check would then have to catch.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence

from quiz_shared.llm import factory as llm_factory
from quiz_shared.models.question import Question

from app.corpus.qa_gates import FACTCHECK_FAIL, QaGates, _language_record, _row
from app.generation import text_hygiene
from app.scoring.machine_approval import machine_approval_block_reason

logger = logging.getLogger(__name__)

# Player-facing text is written by Opus at minimum (project model routing).
REPAIR_MODEL = "claude-opus-5-5"
# Bump whenever the prompt changes; stamped on every repair record.
REPAIR_VERSION = "2026-12-20"
# How `whole_question_check.apply_rules` words a failed explanation claim.
_EXPLANATION_FINDING = "explanation claim "

# Languages whose every text check can run again on the repaired text here:
# English (no language gate) and sk/cs (the language gate). Ukrainian rows get
# their naturalness verdict and wording policy in the importer before the
# gates, so a repaired Ukrainian explanation would be approved unread.
_RECHECKABLE_LANGUAGES = {"en", *text_hygiene.LANGUAGES}

_PROMPT = """You repair the explanation of a voice trivia question. A fact-checker confirmed the question and the correct answer, but could not confirm some claims in the explanation. The player hears the explanation read aloud after answering.

QUESTION: {question}
CORRECT ANSWER: {answer}
LANGUAGE: {language}
EXPLANATION: {explanation}

DISPUTED CLAIMS (none of them may remain):
{claims}

Rewrite the explanation without the disputed claims:
- If a sentence says nothing but a disputed claim, drop the sentence. If it also says something undisputed, keep that part and reword only as much as it takes to read naturally.
- Only remove. Add no fact, number, name, date or detail, and no softer version of a disputed claim ("around", "one of the", "reportedly", "is said to").
- Keep the language, the tone and every undisputed fact exactly as they are.
- The result is one or two natural spoken sentences that say more than the answer alone. If nothing but the answer would be left, give an empty string.

End your reply with ONLY one JSON object on its own line:
{{"explanation": "..."}}"""


def explanation_only(findings: Sequence[str]) -> bool:
    """True when every finding is a claim in the explanation: the question,
    the options and the answer all held. Anything else (a false premise, a
    wrong answer, an explanation that contradicts its own excerpt, where the
    wrong side is unknown) is not repairable and holds the row as before."""
    return bool(findings) and all(f.startswith(_EXPLANATION_FINDING) for f in findings)


def _claims(findings: Sequence[str]) -> list[str]:
    # "explanation claim unsupported: <claim>" -> "<claim>"
    return [f.split(": ", 1)[-1] for f in findings]


def parse(text: str, original: str) -> str | None:
    """The rewritten explanation, or `None` when the reply is unusable or
    breaks the remove-only rule."""
    idx = text.rfind('{"explanation"')
    if idx == -1:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(text[idx:])
    except ValueError:
        return None
    new = data.get("explanation") if isinstance(data, dict) else None
    if not isinstance(new, str):
        return None
    new = " ".join(new.split())
    if not new or new == " ".join(original.split()):
        return None
    if len(new.split()) > len(original.split()):
        return None  # a repair removes; a longer text added something
    return new


class ExplanationRepairer:
    """One model call per repairable question; never raises."""

    def __init__(self, model: str | None = None) -> None:
        self.model = model or REPAIR_MODEL
        self._client = None

    @staticmethod
    def build_prompt(row: Mapping, findings: Sequence[str]) -> str:
        return _PROMPT.format(
            question=row.get("question") or "",
            answer=row.get("correct_answer") or "",
            language=row.get("language") or "en",
            explanation=row.get("explanation") or "",
            claims="\n".join(f"- {c}" for c in _claims(findings)),
        )

    async def rewrite(self, row: Mapping, findings: Sequence[str]) -> str | None:
        original = row.get("explanation") or ""
        if not original.strip() or not explanation_only(findings):
            return None
        try:
            if not llm_factory.chat_available(self.model):
                logger.warning(
                    "ExplanationRepairer unavailable (no route for %s)", self.model
                )
                return None
            if self._client is None:
                self._client = llm_factory.chat_model(self.model)
            reply = await self._client.ainvoke(self.build_prompt(row, findings))
            text = llm_factory.message_text(reply)
        except Exception as exc:  # noqa: BLE001 - a failed repair holds the row
            logger.warning("ExplanationRepairer: LLM call failed (%r)", exc)
            return None
        return parse(text, original) if text else None


async def repair_and_recheck(
    gates: QaGates, q: Question, record: dict, fact_check
) -> str | None:
    """One repair of an explanation-only fail, then the same checks again
    on the new text. Returns `None` (pass) only when the repaired row
    clears them; otherwise the original text is put back and the row is
    held exactly as without the repair. Never loops, never raises."""
    findings = record.get("fact_check", {}).get("findings") or []
    if not explanation_only(findings):
        return FACTCHECK_FAIL
    if q.language not in _RECHECKABLE_LANGUAGES:
        return FACTCHECK_FAIL
    gates.repairs["tried"] += 1
    original = q.explanation
    note = {
        "version": REPAIR_VERSION,
        "model": gates._repairer.model,
        "findings": findings,
    }
    record["explanation_repair"] = note
    try:
        rewritten = await gates._repairer.rewrite(_row(q), findings)
    except Exception:  # the repairer never raises; belt and braces
        logger.exception("gates-v2: explanation repair crashed for %s", q.id)
        rewritten = None
    if not rewritten:
        note["status"] = "no_rewrite"
        return FACTCHECK_FAIL

    q.explanation = rewritten
    second: dict = {}
    try:
        # The deterministic approval guards read the explanation too (e.g. a
        # record claim left without its date once the year is removed). The
        # pipeline evidence does not depend on the text and was checked
        # before the row became a candidate.
        reason = machine_approval_block_reason(q, require_pipeline_evidence=False)
        if reason is None and q.language in text_hygiene.LANGUAGES:
            verdict = (await gates._language([q]))[0]
            second["language"] = _language_record(verdict)
            if not verdict.passed:
                reason = f"language_{verdict.status}"
        if reason is None:
            reason = await fact_check(q, second)
    except Exception:
        logger.exception("gates-v2: re-check after repair crashed for %s", q.id)
        reason = "recheck_error"
    if reason is not None:
        q.explanation = original
        note.update(
            status="recheck_failed",
            attempt=rewritten,
            recheck_reason=reason,
            recheck_findings=second.get("fact_check", {}).get("findings", []),
        )
        return FACTCHECK_FAIL
    note.update(
        status="repaired", original=original, first_fact_check=record["fact_check"]
    )
    record.update(second)
    gates.repairs["repaired"] += 1
    return None
