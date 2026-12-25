"""gates-v2 for new corpus questions (#238 — question QA gates, F6).

A new question that already cleared the #177 machine predicate becomes
`approved` only when every check below passes, in this order (cheap first, so
a row that fails early never costs a paid call):

1. Source quality (F3): the cited host is not a banned kind (forum, e-shop,
   dev host, listicle). An unknown host is not a failure: classifying unknown
   hosts is a later plan step, and the fact-check below must still find the
   claims supported.
2. Language (F4), sk/cs only: the language gate over every visible field plus
   the deterministic text hygiene must say `pass`; `unchecked` holds.
3. Source fetch (F2) + whole-question fact-check (F1) at confidence >= 0.9 on
   the pinned model (`gpt-5-mini` + web, direct OpenAI; never the session
   transport, never another model). An unavailable source passes only by the
   documented step-3 rule: every claim supported at the bar and a replacement
   source proposed (stored for the founder's check; a banned replacement holds).
   The call runs only inside the monthly budget (`factcheck_budget`); over it
   the verdict is `unchecked` with reason "monthly budget reached".
   Opt-in for stock imports (founder 2026-12-09): Opus on the subscription
   decides instead, the paid model checks a sample (`subscription_factcheck`).

A fact-check that fails only on claims in the explanation gets one repair
(founder 2026-12-20, opt-in `repair_explanations`, the importer's default):
the disputed claims are removed, then the language gate and the fact-check
read the new text; it is kept only if they pass (`explanation_repair`).

Anything but `pass` keeps the row `pending_review`; the reasons and the
evidence go into `generation_metadata.extra["gates_v2"]`. Never raises.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from quiz_shared.models.question import GenerationProvenance, Question

from app.corpus.factcheck_budget import FactCheckBudget
from app.generation import text_hygiene
from app.generation.language_gate import UNCHECKED, LanguageGate, LanguageVerdict
from app.scoring.machine_approval import GATE_VERSION
from app.verification import whole_question_check as wq
from app.verification.fact_verifier import FactVerifier
from app.verification.source_fetch import FetchedSource, fetch_source
from app.verification.source_quality import SourceQuality, classify_source

logger = logging.getLogger(__name__)

# The approved fact-check model (#166, 7/7 on the founder reference set).
# Pinned here on purpose: neither `LLM_ROLE_FACTCHECK` nor a session gateway
# may change what decides an approval. A change needs eval data + the founder.
# 2026-12-13: gpt-5-mini was retired by OpenAI; founder picked gpt-5.6-luna.
PINNED_FACTCHECK_MODEL = "gpt-5.6-luna"
# The language gate's verdict decides approval too: the model the eval measured
# (#238 step 4, session:claude-opus-5-5) is pinned; `LLM_ROLE_NATURALNESS` can
# no longer swap it. The gateway stays free (session = no API cost).
PINNED_LANGUAGE_MODEL = "claude-opus-5-5"
LANGUAGE_BATCH = 10  # the eval validated batches of 10
APPROVAL_CONFIDENCE_BAR = 0.9
BUDGET_REACHED = "monthly budget reached"
GATES_KEY = "gates_v2"
FACTCHECK_FAIL = f"factcheck_{wq.FAIL}"


class PinnedFactVerifier(FactVerifier):
    """The approved model on its approved route (direct OpenAI Responses + web)."""

    def __init__(self) -> None:
        super().__init__(PINNED_FACTCHECK_MODEL)

    def _session_model(self) -> None:
        # #238 root cause: session runs silently mapped the fact-check to
        # session:sonnet (5/7 recall vs 7/7). The gate never takes that route.
        return None


class PinnedLanguageGate(LanguageGate):
    """The evaluated model for the approval path; other users of the
    naturalness role are untouched."""

    def __init__(self) -> None:
        super().__init__(PINNED_LANGUAGE_MODEL)


def _quality(url: str) -> SourceQuality:
    """`classify_source` that never raises: an unparsable URL (urlsplit raises
    ValueError, e.g. `http://[::1`) has no usable host, so it counts as banned."""
    try:
        return classify_source(url)
    except ValueError:
        return SourceQuality("banned", "no_host")


@dataclass
class GateOutcome:
    passed: bool
    checked_at: datetime
    reasons: list[str] = field(default_factory=list)
    record: dict = field(default_factory=dict)

    @property
    def short_reason(self) -> str | None:
        """Greppable block reason for the import summary, `None` when passed."""
        return None if self.passed else f"gates_v2={self.reasons[0]}"


def _language_record(verdict: LanguageVerdict) -> dict:
    return {
        "status": verdict.status,
        "findings": verdict.findings,
        "model": verdict.model,
        "version": verdict.version,
    }


def _row(q: Question) -> dict:
    return q.model_dump(mode="json")


def _store(q: Question, record: dict) -> None:
    provenance = q.generation_metadata or GenerationProvenance()
    extra = dict(provenance.extra)
    extra[GATES_KEY] = record
    q.generation_metadata = provenance.model_copy(update={"extra": extra})


class QaGates:
    """Runs gates-v2 over a batch of approval candidates."""

    def __init__(
        self,
        budget: FactCheckBudget,
        *,
        fetch: Callable[[str], Awaitable[FetchedSource]] = fetch_source,
        verifier: FactVerifier | None = None,
        language_gate: LanguageGate | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        subscription_factcheck: bool = False,
        paid_sample: float = 0.0,
        subscription_verifier: FactVerifier | None = None,
        repair_explanations: bool = False,
        repairer=None,  # explanation_repair.ExplanationRepairer
    ) -> None:
        self._budget = budget
        self._fetch = fetch
        self._verifier = verifier or PinnedFactVerifier()
        self._language_gate = language_gate or PinnedLanguageGate()
        self._clock = clock
        self.cost_cents = 0.0
        self.budget_reached = 0
        # Off unless the caller asks: a repair changes the row's text, so only
        # a caller that saves the row afterwards (the importer) may turn it
        # on. The re-gate scripts approve the exact text they read.
        self._repairer = None
        if repair_explanations:
            # Imported here: that module builds on this one.
            from app.corpus import explanation_repair

            self._repairer = repairer or explanation_repair.ExplanationRepairer()
            self._repair = explanation_repair.repair_and_recheck
        self.repairs = dict.fromkeys(("tried", "repaired"), 0)
        # Founder 2026-12-09 (stock imports only): Opus on the subscription
        # approves, the paid model checks a `paid_sample` fraction of passes.
        if not 0.0 <= paid_sample <= 1.0:
            raise ValueError(f"paid_sample must be 0..1, got {paid_sample}")
        self.spot_checks = dict.fromkeys(("run", "agreed", "disagreed", "skipped"), 0)
        self._subscription = None
        if subscription_factcheck:
            # Imported here: that module builds on this one.
            from app.corpus.subscription_factcheck import SubscriptionFactCheck

            self._subscription = SubscriptionFactCheck(
                self, paid_sample, subscription_verifier
            )

    async def check(self, questions: list[Question]) -> dict[str, GateOutcome]:
        """Outcome per question id; also stored on each question."""
        records = {q.id: {"version": GATE_VERSION} for q in questions}
        failed: dict[str, str] = {}
        # When each row's verdict was reached: the row's own `reviewed_at`.
        decided: dict[str, datetime] = {}

        for q in questions:
            quality = _quality(q.source_url or "")
            records[q.id]["source_quality"] = {
                "verdict": quality.verdict,
                "kind": quality.kind,
                "list_version": quality.list_version,
            }
            if quality.banned:
                failed[q.id] = f"source_banned:{quality.kind}"
                decided[q.id] = self._clock()

        lang_rows = [
            q
            for q in questions
            if q.id not in failed and q.language in text_hygiene.LANGUAGES
        ]
        if lang_rows:
            verdicts = await self._language(lang_rows)
            for q, verdict in zip(lang_rows, verdicts):
                records[q.id]["language"] = _language_record(verdict)
                if not verdict.passed:
                    failed[q.id] = f"language_{verdict.status}"
                    decided[q.id] = self._clock()

        fact_check = (
            self._subscription.check if self._subscription else self._fact_check
        )
        for q in questions:
            if q.id not in failed:
                reason = await fact_check(q, records[q.id])
                if reason == FACTCHECK_FAIL and self._repairer is not None:
                    reason = await self._repair(self, q, records[q.id], fact_check)
                decided[q.id] = self._clock()
                if reason is not None:
                    failed[q.id] = reason

        outcomes: dict[str, GateOutcome] = {}
        for q in questions:
            record = records[q.id]
            reason = failed.get(q.id)
            record["verdict"] = "pass" if reason is None else "hold"
            record["reasons"] = [] if reason is None else [reason]
            checked_at = decided.get(q.id) or self._clock()
            record["checked_at"] = checked_at.isoformat()
            _store(q, record)
            outcomes[q.id] = GateOutcome(
                reason is None, checked_at, record["reasons"], record
            )
        return outcomes

    async def _language(self, rows: list[Question]):
        """Batches of 10 (as evaluated); a failed batch only leaves its own
        rows `unchecked`."""
        verdicts: list[LanguageVerdict] = []
        for i in range(0, len(rows), LANGUAGE_BATCH):
            chunk = rows[i : i + LANGUAGE_BATCH]
            try:
                got = await self._language_gate.check([_row(q) for q in chunk])
                if len(got) != len(chunk):
                    raise ValueError(f"{len(got)} verdicts for {len(chunk)} rows")
            except Exception:  # LanguageGate never raises; belt and braces
                logger.exception("gates-v2: language gate failed")
                got = [LanguageVerdict(UNCHECKED) for _ in chunk]
            verdicts += got
        return verdicts

    async def _fact_check(self, q: Question, record: dict) -> str | None:
        """Fetch the source and fact-check the whole question within budget."""
        try:
            reservation = await self._budget.reserve(q.id, PINNED_FACTCHECK_MODEL)
        except Exception:  # no counter, no paid call
            logger.exception("gates-v2: spend counter unavailable; fact-check skipped")
            record["fact_check"] = {
                "verdict": wq.UNCHECKED,
                "hold_reasons": ["spend counter unavailable"],
            }
            return "factcheck_unchecked:spend counter unavailable"
        if reservation is None:
            if not self.budget_reached:
                logger.error(
                    "gates-v2: MONTHLY FACT-CHECK BUDGET REACHED (cap %.2f USD). "
                    "New questions stay pending_review unchecked until next month "
                    "or a higher QA_FACTCHECK_MONTHLY_CAP_USD.",
                    self._budget.cap_cents / 100,
                )
            self.budget_reached += 1
            record["fact_check"] = {
                "verdict": wq.UNCHECKED,
                "hold_reasons": [BUDGET_REACHED],
            }
            return f"factcheck_unchecked:{BUDGET_REACHED}"

        cost = self._budget.estimate_cents  # kept if the check blows up
        try:
            source = await self._fetch(q.source_url or "")
            result = await wq.check_whole_question(
                _row(q), source, self._verifier, bar=APPROVAL_CONFIDENCE_BAR
            )
            cost = result.cost_cents
            # OpenAI may have billed a call that failed, timed out or came back
            # without usage (cost 0): never settle such a call to 0.
            called = "fact-check model not configured" not in result.hold_reasons
            if called and (result.verdict == wq.UNCHECKED or cost <= 0):
                cost = max(cost, self._budget.estimate_cents)
        except Exception:  # never raises; a crash holds the row
            logger.exception("gates-v2: fact-check crashed for %s", q.id)
            record["fact_check"] = {
                "verdict": wq.UNCHECKED,
                "hold_reasons": ["fact-check error"],
            }
            return "factcheck_unchecked:error"
        finally:
            self.cost_cents += cost
            try:
                await self._budget.settle(reservation, cost)
            except Exception:  # the estimate stays counted
                logger.exception(
                    "gates-v2: could not settle reservation %s", reservation
                )

        record["source_fetch"] = {
            "status": source.status,
            "reason": source.reason,
            "revid": source.revid,
            "content_hash": source.content_hash,
            "fetched_at": source.fetched_at,
        }
        record["fact_check"] = {
            "verdict": result.verdict,
            "model": PINNED_FACTCHECK_MODEL,
            "confidence": result.confidence,
            "findings": result.findings,
            "hold_reasons": result.hold_reasons,
            "excerpt_found": result.excerpt_found,
            "replacement_source_url": result.replacement_source_url,
            "source_status": result.source_status,
            "cost_cents": result.cost_cents,
        }
        if result.verdict != wq.PASS:
            return f"factcheck_{result.verdict}"
        replacement = result.replacement_source_url
        if replacement and _quality(replacement).banned:
            return "factcheck_hold:replacement_source_banned"
        return None
