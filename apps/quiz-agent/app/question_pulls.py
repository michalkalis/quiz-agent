"""Pull a question from new draws after 3 different players report it
(#255 — players can report a problem with a question, step 255.4).

When a report makes the number of different accounts that reported a question
reach ``PULL_THRESHOLD``, one ``question_pulls`` row with status ``pulled`` is
written in the same transaction as the report. From then on the retriever's
drawing paths (``exclude_pulled=True``) leave the question out; fixed sets
already drawn (a daily challenge, a shared quiz) keep it.

The founder decides later: ``returned`` puts the question back into draws,
``retired`` keeps it out (``set_pull_status``). A returned question is not
pulled again by the reports it was returned with: only once
``PULL_THRESHOLD`` accounts that had not reported it before the return report
it (founder, 2026-12-09; a report keeps its first ``created_at`` when the
same account sends it again).

The durable record is the table. A ``repository_dispatch`` to the private
triage repo (an issue the founder and agents can read without production
access) and a mail are the extra signals; both run after the response and
neither can fail the player's report.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import datetime
from typing import Any

from quiz_shared import ops_alerts
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from .db.base import utcnow
from .db.models import QuestionPull, QuestionReport
from .triage import dispatch as triage

logger = logging.getLogger(__name__)

PULL_THRESHOLD = 3
EVENT_TYPE = "question_pulled"
ISSUE_LABEL = "question-pulled"
DECISIONS = ("returned", "retired")
NO_REASON = "none"
REPORTS_PAGE = "https://pack.trubbo.app/web/reports"
TITLE_QUESTION_CHARS = 60

# Slovak labels of the reason codes (plan, "Dôvody"), for the founder's issue.
REASON_LABELS_SK = {
    "wrong_fact": "Odpoveď alebo fakt nesedí",
    "source": "Problém so zdrojom",
    "answer_rejected": "Moju odpoveď to neuznalo",
    "unclear": "Otázka je nejasná",
    "many_answers": "Viac odpovedí je správnych",
    "gives_away": "Otázka prezrádza odpoveď",
    "language": "Chyba v jazyku alebo preklade",
    "repeated": "Táto otázka už bola",
    NO_REASON: "Bez dôvodu (len označená)",
}


async def record_pull_if_due(
    db: AsyncSession, question_id: str, now: datetime | None = None
) -> dict[str, Any] | None:
    """Write a ``pulled`` row when the question's reports call for one.

    Runs inside the report's own transaction, after its row is written, so
    the count includes it. Returns the new pull as plain values (for the
    notifications after the response), or None when nothing was pulled.
    """
    reports = (
        await db.execute(
            select(QuestionReport.reasons, QuestionReport.created_at).where(
                QuestionReport.question_id == question_id
            )
        )
    ).all()
    # One row per account and question, so rows are different accounts.
    if len(reports) < PULL_THRESHOLD:
        return None

    latest = (
        await db.execute(
            select(QuestionPull)
            .where(QuestionPull.question_id == question_id)
            .order_by(QuestionPull.pulled_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest is not None:
        if latest.status != "returned":
            return None  # already pulled, or retired for good
        new = sum(1 for r in reports if r.created_at > latest.decided_at)
        if new < PULL_THRESHOLD:
            return None  # fewer than three new reporters since the return

    counts: Counter[str] = Counter()
    for reasons, _ in reports:
        counts.update(reasons or [NO_REASON])
    now = now or utcnow()
    values = {
        "id": uuid.uuid4(),
        "question_id": question_id,
        "pulled_at": now,
        "reason_counts": dict(sorted(counts.items())),
        "reporter_count": len(reports),
        "status": "pulled",
    }
    # Two reports racing past the threshold: the partial unique index lets
    # one pull through, the other becomes a no-op.
    pull_id = (
        await db.execute(
            pg_insert(QuestionPull)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=["question_id"],
                index_where=text("status <> 'returned'"),
            )
            .returning(QuestionPull.id)
        )
    ).scalar_one_or_none()
    return values if pull_id is not None else None


async def set_pull_status(
    sessionmaker, question_id: str, status: str, now: datetime | None = None
) -> bool:
    """The founder's decision on a pulled question: ``returned`` (drawn
    again) or ``retired`` (stays out). True when a pulled row was decided."""
    if status not in DECISIONS:
        raise ValueError(f"status must be one of {DECISIONS}, not {status!r}")
    async with sessionmaker() as db:
        result = await db.execute(
            update(QuestionPull)
            .where(
                QuestionPull.question_id == question_id,
                QuestionPull.status == "pulled",
            )
            .values(status=status, decided_at=now or utcnow())
        )
        await db.commit()
    return result.rowcount > 0


def pulled_payload(pull: dict[str, Any], question) -> dict[str, Any]:
    """``question_pulled`` client_payload: the question and the counts, with
    the issue's title and body ready, so the triage side only files it. Never
    a player's text, answer or account id."""
    question_text = (getattr(question, "question", None) or "").strip()
    language = (getattr(question, "language", None) or "en") if question else None
    counts = pull["reason_counts"]
    short = question_text[:TITLE_QUESTION_CHARS] + (
        "…" if len(question_text) > TITLE_QUESTION_CHARS else ""
    )
    title = f"Stiahnutá otázka: {short or pull['question_id']}"
    reason_lines = [
        f"- {REASON_LABELS_SK.get(code, code)}: {n}"
        for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    n = pull["reporter_count"]
    players = f"{n} rôzni hráči" if n < 5 else f"{n} rôznych hráčov"
    body = "\n".join(
        [
            (
                f"Otázku nahlásili {players}, preto sa už "
                "nelosuje do nových kvízov. Denná výzva a zdieľané kvízy, ktoré ju "
                "už majú, ju hrajú ďalej."
            ),
            "",
            (
                f"**Otázka** ({language or '?'}): "
                f"{question_text or '(text otázky sa nepodarilo načítať)'}"
            ),
            "",
            f"**Id:** `{pull['question_id']}`",
            "",
            "**Dôvody** (počet hráčov):",
            *reason_lines,
            "",
            f"Rozhodni na stránke Hlásenia: {REPORTS_PAGE}",
            "",
            "**Vrátiť** = otázka sa znova losuje, **Vyradiť** = ostáva mimo hry.",
        ]
    )
    return {
        "id": str(pull["id"]),
        "question_id": pull["question_id"],
        "question_text": question_text[: triage.TEXT_MAX_CHARS],
        "language": language,
        "reason_counts": counts,
        "reporter_count": pull["reporter_count"],
        "pulled_at": pull["pulled_at"].isoformat(),
        "label": ISSUE_LABEL,
        "title": title,
        "body": body,
    }


def mail_text(payload: dict[str, Any]) -> tuple[str, str]:
    """Subject and plain-text body of the founder's mail (second signal)."""
    return f"Trubbo: {payload['title']}", payload["body"].replace("**", "")


async def notify_pull(pull: dict[str, Any], question_store, sessionmaker) -> None:
    """Triage issue + mail for one new pull, after the response.

    Never raises: the pull is already recorded, and the player's report was
    answered before this runs; a slow or failing GitHub or mail service may
    only cost the extra signal (logged), never the report or the pull.
    """
    try:
        question = None
        if question_store is not None:
            try:
                question = await question_store.get(pull["question_id"])
            except Exception as e:  # noqa: BLE001 — the issue still goes out
                logger.warning("Pulled question lookup failed: %r", e)
        payload = pulled_payload(pull, question)
        if not await triage.dispatch(EVENT_TYPE, payload, sessionmaker):
            logger.warning("Question pull %s not sent to triage", pull["id"])
        await ops_alerts.send_email_async(*mail_text(payload))
    except Exception as e:  # noqa: BLE001 — see docstring
        logger.warning("Question pull %s notification failed: %r", pull["id"], e)
