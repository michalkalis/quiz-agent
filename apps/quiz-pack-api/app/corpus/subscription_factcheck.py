"""Subscription fact-check for stock imports (#238 — question QA gates).

Founder 2026-12-09: for manual stock imports the App Store approval may be
decided by the whole-question fact-check on Claude Opus over the Claude
subscription (no API cost); the paid model (`gpt-5-mini` + web, monthly cap)
runs only on a random sample as a spot check. Evidence: Opus caught 7 of 7
confirmed findings and was stricter than gpt-5-mini, Sonnet only 5 of 7
(docs/testing/runs/qa-gates-238-subscription-eval-2026-12-07/README.md), so the
model is pinned to Opus.

Opt-in only (`QaGates(subscription_factcheck=True)`); the production worker
keeps the paid gate. Same prompt, pass rules and confidence bar as the paid
gate; only the transport and the model differ.
"""

from __future__ import annotations

import hashlib
import logging

from quiz_shared.models.question import Question

from app.corpus.qa_gates import (
    APPROVAL_CONFIDENCE_BAR,
    PINNED_FACTCHECK_MODEL,
    QaGates,
    _quality,
    _row,
)
from app.verification import whole_question_check as wq
from app.verification.fact_verifier import FactVerifier

logger = logging.getLogger(__name__)

SUBSCRIPTION_FACTCHECK_MODEL = "session:opus"
SPOT_CHECK_FAIL = "factcheck_spot_check_fail"


class PinnedSubscriptionVerifier(FactVerifier):
    """Opus on the subscription (`claude -p` + web), nothing else.

    `_session_model` is constant, so neither `LLM_ROLE_FACTCHECK`,
    `LLM_SESSION_MAP` nor the gateway can swap the model, and the call can
    never fall through to a paid API branch (a failed session call is
    `unchecked`, which holds the row)."""

    def __init__(self) -> None:
        super().__init__(SUBSCRIPTION_FACTCHECK_MODEL)

    def _session_model(self) -> str:
        return SUBSCRIPTION_FACTCHECK_MODEL


def in_paid_sample(question_id: str, fraction: float) -> bool:
    """Stable per id across runs and machines (sha256, not the salted hash())."""
    digest = hashlib.sha256(question_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 < fraction


class SubscriptionFactCheck:
    """Replaces `QaGates._fact_check` for one gates instance."""

    def __init__(
        self, gates: QaGates, paid_sample: float, verifier: FactVerifier | None = None
    ) -> None:
        self._gates = gates
        self._paid_sample = paid_sample
        self._verifier = verifier or PinnedSubscriptionVerifier()

    async def check(self, q: Question, record: dict) -> str | None:
        reason = await self._opus(q, record)
        if reason is None and in_paid_sample(q.id, self._paid_sample):
            reason = await self._spot_check(q, record)
        return reason

    async def _opus(self, q: Question, record: dict) -> str | None:
        try:
            source = await self._gates._fetch(q.source_url or "")
            result = await wq.check_whole_question(
                _row(q), source, self._verifier, bar=APPROVAL_CONFIDENCE_BAR
            )
        except Exception:  # never raises; a crash holds the row
            logger.exception("gates-v2: subscription fact-check crashed for %s", q.id)
            record["fact_check"] = {
                "verdict": wq.UNCHECKED,
                "model": SUBSCRIPTION_FACTCHECK_MODEL,
                "hold_reasons": ["fact-check error"],
            }
            return "factcheck_unchecked:error"

        record["source_fetch"] = {
            "status": source.status,
            "reason": source.reason,
            "revid": source.revid,
            "content_hash": source.content_hash,
            "fetched_at": source.fetched_at,
        }
        record["fact_check"] = {
            "verdict": result.verdict,
            "model": SUBSCRIPTION_FACTCHECK_MODEL,
            "confidence": result.confidence,
            "findings": result.findings,
            "hold_reasons": result.hold_reasons,
            "excerpt_found": result.excerpt_found,
            "replacement_source_url": result.replacement_source_url,
            "source_status": result.source_status,
            "cost_cents": 0.0,  # flat-fee subscription
        }
        if result.verdict != wq.PASS:
            return f"factcheck_{result.verdict}"
        replacement = result.replacement_source_url
        if replacement and _quality(replacement).banned:
            return "factcheck_hold:replacement_source_banned"
        return None

    async def _spot_check(self, q: Question, record: dict) -> str | None:
        """The paid gate, unchanged (budget reserve/settle, pinned verifier),
        on a scratch record; its verdict lands in `record["spot_check"]`."""
        counts = self._gates.spot_checks
        scratch: dict = {}
        reason = await self._gates._fact_check(q, scratch)
        paid = scratch.get("fact_check", {})
        entry = {
            "model": PINNED_FACTCHECK_MODEL,
            **{
                k: paid.get(k)
                for k in (
                    "verdict",
                    "confidence",
                    "findings",
                    "hold_reasons",
                    "cost_cents",
                )
            },
        }
        record["spot_check"] = entry
        if reason is not None and reason.startswith("factcheck_unchecked"):
            # The founder made Opus the approver; the paid model is a sample,
            # not a gate. A spot check that could not run (budget reached,
            # counter down, error) keeps the Opus pass and says why.
            counts["skipped"] += 1
            entry["skipped"] = "; ".join(paid.get("hold_reasons") or [reason])
            return None
        counts["run"] += 1
        if reason is None:
            counts["agreed"] += 1
            return None
        # A real answer that disagrees with Opus: the row waits for a human.
        counts["disagreed"] += 1
        entry["reason"] = reason
        logger.warning(
            "gates-v2: spot check disagrees with Opus on %s (%s)", q.id, reason
        )
        return SPOT_CHECK_FAIL
