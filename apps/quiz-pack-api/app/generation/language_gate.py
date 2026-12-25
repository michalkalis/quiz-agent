"""#238 — question QA gates, step 4 (F4): sk/cs language gate over ALL fields.

The #211 naturalness check reads the question stem only and only labels it
(``naturalness_check.py``); prod shipped grammar errors in explanations and
answers (c2fc5499 "Oprava fúzov", bbac6ab1 "vyhadzujú dobrým dôvodom", e1d3a1f7
"maso nezkazí"). This gate reads question, answer, options and explanation
with the same configured ``NATURALNESS`` model (no swap) and returns a verdict
an approval rule can use: ``pass``, ``fail`` with findings, or ``unchecked``
(model unavailable or answer unusable — an approval rule must treat it as a
hold, never as a pass). Deterministic hygiene (``text_hygiene``) is folded in.

Exposed for the step-5 wiring; no importer or approval code calls it yet.
NEVER raises.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from quiz_shared.llm import factory as llm_factory

from app.generation import text_hygiene
from app.generation.naturalness_check import PROBLEM_KINDS

logger = logging.getLogger(__name__)

PROMPT_VERSION = 1
PASS, FAIL, UNCHECKED = "pass", "fail", "unchecked"

_PROMPT = """You are a native Slovak and Czech proofreader of a voice quiz. \
Every field below is read aloud to players: the question, the answer, the \
options and the explanation. Judge each field as a native speaker of its \
language would hear it.

Report only real errors a native listener would notice:
- "grammar": a grammar or spelling error, a wrong case or ending, a missing \
reflexive "sa"/"se" or preposition, wrong gender agreement, an answer whose \
case does not fit the question.
- "unnatural": a wrong word or collocation (sk "oprava fúzov" for trimming, \
proper "úprava fúzov"), a reversed or garbled sentence, a sentence without a \
clear subject, a stray leftover fragment.
- "calque": an English construction carried over literally.
- "neighbour": a Czech word in a Slovak text or the reverse.
Do not flag style you would merely phrase differently, common colloquial \
forms, short answers without a verb, or facts (facts are checked elsewhere).

Respond with JSON only, no prose:
{"checks": [{"index": <1-based int>, "ok": <bool>, "problems": \
[{"field": "question|answer|options|explanation", "kind": "<kind>", \
"quote": "<exact words>"}]}]}

Questions:
"""


@dataclass
class LanguageVerdict:
    status: str  # PASS | FAIL | UNCHECKED
    findings: list[str] = field(default_factory=list)
    model: str | None = None
    version: int = PROMPT_VERSION

    @property
    def passed(self) -> bool:
        return self.status == PASS


def combine(
    row: Mapping, model_findings: list[str] | None, english: Mapping | None = None
) -> LanguageVerdict:
    """Model findings (``None`` = model gave no verdict) + deterministic hygiene
    (+ parity with the English parent for a translation) → one verdict."""
    findings = text_hygiene.hygiene_findings(row)
    if english is not None:
        findings += text_hygiene.translation_parity_findings(english, row)
    findings += model_findings or []
    if findings:
        return LanguageVerdict(FAIL, findings, llm_factory.NATURALNESS)
    status = UNCHECKED if model_findings is None else PASS
    return LanguageVerdict(status, [], llm_factory.NATURALNESS)


class LanguageGate:
    """Batched model check of all player-visible sk/cs fields; never raises."""

    def __init__(self, model: str | None = None) -> None:
        self.model = model or llm_factory.NATURALNESS
        self._client = None

    @staticmethod
    def build_prompt(rows: Sequence[Mapping]) -> str:
        lines = [_PROMPT]
        for i, row in enumerate(rows, start=1):
            lines.append(f"{i}. [{row.get('language')}]")
            for name, text in text_hygiene.visible_fields(row).items():
                lines.append(f"   {name}: {text}")
        return "\n".join(lines)

    @staticmethod
    def parse(text: str, n: int) -> list[list[str] | None]:
        """Findings per row (``[]`` = ok); ``None`` where the model gave no
        consistent verdict."""
        result: list[list[str] | None] = [None] * n
        start, end = text.find("{"), text.rfind("}") + 1
        try:
            items = json.loads(text[start:end]).get("checks") if start >= 0 else None
        except (ValueError, AttributeError):
            items = None
        if not isinstance(items, list):
            logger.warning("LanguageGate: no usable 'checks' list in response")
            return result
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                idx = int(item.get("index"))
            except (TypeError, ValueError):
                continue
            problems = [
                f"{p.get('field') or 'text'}: {p['kind']} “{str(p.get('quote') or '').strip()}”"
                for p in item.get("problems") or []
                if isinstance(p, dict) and p.get("kind") in PROBLEM_KINDS
            ]
            ok = item.get("ok")
            if 1 <= idx <= n and (
                (ok is True and not problems) or (ok is False and problems)
            ):
                result[idx - 1] = problems
        return result

    async def _complete(self, prompt: str) -> str | None:
        try:
            if self._client is None:
                self._client = llm_factory.chat_model(self.model)
            return llm_factory.message_text(await self._client.ainvoke(prompt))
        except Exception as exc:  # noqa: BLE001 - never raises
            logger.warning("LanguageGate: LLM call failed (%r)", exc)
            return None

    async def model_findings(self, rows: Sequence[Mapping]) -> list[list[str] | None]:
        """One call per batch; rows outside sk/cs get ``[]`` without a call."""
        result: list[list[str] | None] = [[] for _ in rows]
        idx = [
            i for i, r in enumerate(rows) if r.get("language") in text_hygiene.LANGUAGES
        ]
        if not idx:
            return result
        try:
            if not llm_factory.chat_available(self.model):
                logger.warning("LanguageGate unavailable (no route for %s)", self.model)
                text = None
            else:
                text = await self._complete(self.build_prompt([rows[i] for i in idx]))
            parsed = self.parse(text, len(idx)) if text else [None] * len(idx)
        except Exception as exc:  # noqa: BLE001 - never propagate into a caller
            logger.warning("LanguageGate failed (%r)", exc)
            parsed = [None] * len(idx)
        for i, found in zip(idx, parsed):
            result[i] = found
        return result

    async def check(
        self, rows: Sequence[Mapping], english: Sequence[Mapping | None] | None = None
    ) -> list[LanguageVerdict]:
        """Verdict per row; ``english[i]`` is the parent of a translated row."""
        found = await self.model_findings(rows)
        parents = english or [None] * len(rows)
        verdicts = [combine(r, f, e) for r, f, e in zip(rows, found, parents)]
        for v in verdicts:
            v.model = self.model  # the model that judged, not the role default
        return verdicts
