"""#238 — question QA gates, F1 + F3: fact-check the whole question.

The #166 verifier (`fact_verifier.py`, unchanged for its callers) sees only
the question-answer pair, so false explanations reached players. This mode
gives the same approved model (`gpt-5-mini` + web, same transport) everything
the player sees and hears plus the source text our code fetched (F2). The
model decomposes the fields into atomic claims and labels each one with a
citation (FActScore / SAFE / FacTool pattern, adopted as a prompt). The pass
rules are applied here, in code, not by the model:

- checkable claim not `supported` -> finding; framing claim -> finding only
  when `contradicted`;
- a false claim in the question is a finding even when the answer is right;
- explanation contradicting its own `source_excerpt` -> finding;
- no findings but confidence below `CONFIDENCE_BAR` -> hold.

An excerpt that is not literally on the page is NOT a finding by itself (most
stored excerpts are paraphrases); it is passed to the model as context only.
An unavailable source is not a failure: the model checks on the web and may
propose a replacement page. With every claim supported at the bar the question
passes and the proposal (`replacement_source_url`, `source_status`
"unavailable:...") still goes to the founder's check (the model never approves
its own evidence); with no replacement -> hold.
Could not check (API error, or no claims JSON even after one retry) ->
`unchecked`: the caller treats it as a hold (fail-closed), but it is never
confused with "claims failed".
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.verification.excerpt_check import check_excerpt
from app.verification.fact_verifier import FactVerifier
from app.verification.source_fetch import FetchedSource

# Starting point from the plan; the eval reports precision/recall per bar.
CONFIDENCE_BAR = float(os.getenv("QA_CONFIDENCE_BAR", "0.9"))
MAX_SOURCE_CHARS = 14_000  # ~3.5k tokens of evidence, cheap next to web search
_MAX_OUTPUT_TOKENS = 12_000  # reasoning + a claims list; 4096 truncated replies
PROMPT_FILE = Path(__file__).resolve().parents[2] / "prompts/whole_question_factcheck.md"

PASS, FAIL, HOLD, UNCHECKED = "pass", "fail", "hold", "unchecked"


@dataclass
class Claim:
    field: str
    claim: str
    kind: str  # "checkable" | "framing"
    status: str  # "supported" | "unsupported" | "contradicted"
    evidence: str = ""
    citation: str = ""
    citation_url: str = ""


@dataclass
class WholeQuestionResult:
    verdict: str  # pass | fail | hold | unchecked (the caller treats it as a hold)
    findings: list[str] = field(default_factory=list)
    hold_reasons: list[str] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    confidence: float = 0.0
    source_status: str = ""  # "ok" | "unavailable:<reason>"
    excerpt_found: bool | None = None
    replacement_source_url: str | None = None  # needs the founder's check
    cost_cents: float = 0.0


def _options_text(possible_answers) -> str:
    if not possible_answers:
        return "none (open answer)"
    if isinstance(possible_answers, dict):
        return "; ".join(f"{k}) {v}" for k, v in possible_answers.items())
    return "; ".join(str(v) for v in possible_answers)


def _relevant_text(text: str, question: dict, limit: int = MAX_SOURCE_CHARS) -> str:
    """The source text, or for long pages the paragraphs that share the most
    words with the question fields, kept in page order."""
    if len(text) <= limit:
        return text
    probe = " ".join(
        str(question.get(k) or "")
        for k in ("question", "correct_answer", "explanation", "source_excerpt")
    )
    words = {w for w in re.findall(r"\w{4,}", probe.lower())}
    paras = [p for p in text.split("\n") if p.strip()]
    ranked = sorted(
        range(len(paras)),
        key=lambda i: -len(words & set(re.findall(r"\w{4,}", paras[i].lower()))),
    )
    keep, size = set(), 0
    for i in ranked:
        if size + len(paras[i]) > limit:
            continue
        keep.add(i)
        size += len(paras[i]) + 1
    return "\n".join(paras[i] for i in sorted(keep))


def build_prompt(question: dict, source: FetchedSource) -> str:
    status = "available" if source.ok else f"UNAVAILABLE: {source.reason}"
    return PROMPT_FILE.read_text().format(
        question=question["question"],
        options=_options_text(question.get("possible_answers")),
        answer=question["correct_answer"],
        explanation=question.get("explanation") or "none",
        language=question.get("language") or "en",
        source_url=question.get("source_url") or "none",
        source_excerpt=question.get("source_excerpt") or "none",
        source_status=status,
        source_text=_relevant_text(source.text, question) if source.ok else "(none, use web search)",
    )


def parse_reply(text: str) -> dict | None:
    idx = text.rfind('{"claims"')
    if idx == -1:
        idx = text.rfind("{")
    if idx == -1:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(text[idx:])
    except ValueError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("claims"), list) else None


def _claims(data: dict) -> list[Claim]:
    out = []
    for c in data["claims"]:
        if not isinstance(c, dict):
            continue
        out.append(Claim(
            field=str(c.get("field") or ""),
            claim=str(c.get("claim") or ""),
            kind=str(c.get("kind") or "checkable").lower(),
            status=str(c.get("status") or "unsupported").lower(),
            evidence=str(c.get("evidence") or ""),
            citation=str(c.get("citation") or ""),
            citation_url=str(c.get("citation_url") or ""),
        ))
    return out


def apply_rules(
    data: dict, source: FetchedSource, bar: float = CONFIDENCE_BAR
) -> WholeQuestionResult:
    """Turn the model's claim labels into a verdict (deterministic)."""
    claims = _claims(data)
    findings = []
    for c in claims:
        bad = c.status != "supported" if c.kind != "framing" else c.status == "contradicted"
        if bad:
            label = "false premise in the question" if c.field == "question" else f"{c.field} claim"
            findings.append(f"{label} {c.status}: {c.claim}")
    if data.get("answer_correct") is False:
        findings.append("correct answer is wrong")
    if str(data.get("explanation_vs_excerpt", "")).lower() == "contradicts":
        findings.append("explanation contradicts its own source_excerpt")
    try:
        confidence = max(0.0, min(1.0, float(data.get("confidence"))))
    except (TypeError, ValueError):
        confidence = 0.0
    replacement = data.get("replacement_source_url")
    replacement = replacement if isinstance(replacement, str) and replacement.startswith("http") else None

    holds = []
    if not findings:
        if confidence < bar:
            holds.append(f"confidence {confidence:.2f} below bar {bar:.2f}")
        if not source.ok and not replacement:
            holds.append(f"no verifiable source ({source.reason})")
    verdict = FAIL if findings else HOLD if holds else PASS
    return WholeQuestionResult(
        verdict=verdict, findings=findings, hold_reasons=holds, claims=claims,
        confidence=confidence, replacement_source_url=replacement,
        source_status="ok" if source.ok else f"unavailable:{source.reason}",
    )


async def check_whole_question(
    question: dict,
    source: FetchedSource,
    verifier: FactVerifier | None = None,
    bar: float = CONFIDENCE_BAR,
) -> WholeQuestionResult:
    """Fact-check every field of `question` against the fetched `source`."""
    verifier = verifier or FactVerifier()
    excerpt_found = None
    if source.ok and question.get("source_excerpt"):
        excerpt_found = check_excerpt(question["source_excerpt"], source.text).found
    if not verifier._available():
        return WholeQuestionResult(UNCHECKED, hold_reasons=["fact-check model not configured"])
    prompt = build_prompt(question, source)
    text, cost = await verifier._call(prompt, _MAX_OUTPUT_TOKENS)
    data = parse_reply(text) if text else None
    if text and data is None:  # a glitchy reply is retried once; a failed call is not
        text, retry_cost = await verifier._call(prompt, _MAX_OUTPUT_TOKENS)
        cost += retry_cost
        data = parse_reply(text) if text else None
    if data is None:
        reason = "fact-check call failed" if text is None else "reply had no claims JSON"
        return WholeQuestionResult(UNCHECKED, hold_reasons=[reason], cost_cents=cost,
                                   excerpt_found=excerpt_found)
    result = apply_rules(data, source, bar)
    result.cost_cents = cost
    result.excerpt_found = excerpt_found
    return result
