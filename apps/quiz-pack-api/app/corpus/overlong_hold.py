"""Hold overlong questions out of the App Store version (#261 — plain, direct questions).

Founder 2026-12-13: an approved adult question text longer than the word limit
(30 now, tightened step by step) leaves the App Store version until it has been
shortened and checked again. This holds exactly those texts, per text, with the
status model the serve path already reads, and can undo it exactly.

- A question row (English or native sk/cs/uk): `approved -> pending_review`,
  `approval_revoked` = the hold record (kind `overlong_hold`, reason, who,
  when, the old approval fingerprint and the previous `approval_revoked`).
  App Store sessions serve `approved` only; TestFlight also serves
  `pending_review`, so beta testers keep the held texts (founder 2026-08-28).
- An sk/cs translation row: `approved -> pending`, `verification.overlong_hold`
  = the hold record, its language leaves the parent's `approved_languages`.
  Neither channel serves a `pending` translation.

Per text: a long English parent is held on its own row; its short translations
keep their `approved` status, but no App Store session can reach them while the
parent is not `approved` (the retriever filters the parent's status). A long
translation of a short parent is held alone; the parent keeps playing, and an
sk/cs App Store session then gets the parent through the serve-time machine
translation, as for any English question without a stored translation.

Release puts back exactly the state the hold took away, and only while the text
is still the one that was approved (same fingerprint; for a translation also
the same English source). A shortened text does not come back this way: it goes
through gates-v2 like any edited text (#238 F5).

Kids/family rows (`age_band` set or category `family-*`) and pack rows are never
selected. Word count = whitespace tokens of the question text, options excluded.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from quiz_shared.utils.source_hash import TRANSLATED_SOURCE_FIELDS, source_hash_for
from sqlalchemy import text

HOLD_KIND = "overlong_hold"
HOLD_KEY = "overlong_hold"  # key in question_translations.verification
REASON = "overlong, awaiting shortening"
TRANSLATION_GATE = "translation-gate"  # = text_edit.TRANSLATION_GATE
CHANGED_SINCE_READ = "changed_since_read"
TEXT_CHANGED = "text_changed_since_hold"
SOURCE_CHANGED = "english_source_changed_since_hold"

_ADULT = (
    "q.pack_id IS NULL AND q.age_band IS NULL "
    "AND coalesce(q.category, '') NOT LIKE 'family-%'"
)
_HELD_PARENT = "(q.review_status = 'pending_review' AND q.approval_revoked->>'kind' = :kind)"
_QUESTIONS_SQL = text(
    "SELECT q.id, coalesce(q.language, 'en') AS lang, q.category, q.question, "
    "q.reviewed_by, q.approval_fingerprint, q.approval_revoked "
    f"FROM questions q WHERE q.review_status = 'approved' AND {_ADULT}"
)
# Translations of an approved English parent, or of one this hold took out
# (tightening the limit later must still reach the parent's translations).
_TRANSLATIONS_SQL = text(
    "SELECT t.id, t.question_id, t.language AS lang, q.category, t.question, "
    "t.approval_fingerprint, q.language_dependent, "
    "(q.review_status = 'approved') AS parent_approved "
    "FROM question_translations t JOIN questions q ON q.id = t.question_id "
    f"WHERE t.status = 'approved' AND coalesce(q.language, 'en') = 'en' AND {_ADULT} "
    f"AND (q.review_status = 'approved' OR {_HELD_PARENT})"
)


def word_count(stem: str | None) -> int:
    """Whitespace tokens of the question text (the measurement of 2026-12-13)."""
    return len((stem or "").split())


@dataclass
class Text:
    kind: str  # "question" | "translation"
    id: str
    question_id: str
    lang: str
    category: str
    words: int
    row: dict[str, Any]


@dataclass
class HoldPlan:
    max_words: int
    texts: list[Text] = field(default_factory=list)

    @property
    def long(self) -> list[Text]:
        return [t for t in self.texts if t.words > self.max_words]

    def long_question_ids(self) -> set[str]:
        return {t.id for t in self.long if t.kind == "question"}

    def interplay(self) -> dict[str, Counter]:
        """How a held text touches the other texts of the same question."""
        long_q = self.long_question_ids()
        out = {"pulled_with_parent": Counter(), "live_translation_fallback": Counter()}
        for t in self.texts:
            if t.kind != "translation" or not t.row["parent_approved"]:
                continue
            short = t.words <= self.max_words
            if short and t.question_id in long_q:
                out["pulled_with_parent"][t.lang] += 1
            elif not short and t.question_id not in long_q and not t.row["language_dependent"]:
                out["live_translation_fallback"][t.lang] += 1
        return out


async def plan_hold(
    conn: Any, max_words: int, languages: Sequence[str] | None = None
) -> HoldPlan:
    """Every approved adult text the player can be served, with its word count."""
    plan = HoldPlan(max_words)
    params = {"kind": HOLD_KIND}
    for kind, sql in (("question", _QUESTIONS_SQL), ("translation", _TRANSLATIONS_SQL)):
        for r in (await conn.execute(sql, params)).mappings().all():
            row = dict(r)
            if languages and row["lang"] not in languages:
                continue
            qid = str(row.get("question_id") or row["id"])
            plan.texts.append(
                Text(kind, str(row["id"]), qid, row["lang"], row["category"] or "",
                     word_count(row["question"]), row)
            )
    return plan


def _record(t: Text, actor: str, at: str, max_words: int, **extra: Any) -> dict:
    return {
        "kind": HOLD_KIND,
        "reason": REASON,
        "actor": actor,
        "at": at,
        "max_words": max_words,
        "words": t.words,
        "approval_fingerprint": t.row["approval_fingerprint"],
        **extra,
    }


async def apply_hold(conn: Any, plan: HoldPlan, actor: str) -> dict[str, list[str]]:
    """Hold every long text of `plan` in the caller's transaction.

    A row is written only while it is still approved with the fingerprint that
    was read; otherwise it is reported as `changed_since_read`.
    """
    if not actor.strip():
        raise ValueError("a hold needs --applied-by")
    at = datetime.now(UTC).isoformat()
    done: dict[str, list[str]] = {"question": [], "translation": [], CHANGED_SINCE_READ: []}
    for t in plan.long:
        if t.kind == "question":
            rec = _record(t, actor, at, plan.max_words, approved_by=t.row["reviewed_by"],
                          previous_approval_revoked=t.row["approval_revoked"])
            n = (await conn.execute(text(
                "UPDATE questions SET review_status = 'pending_review', "
                "approval_revoked = CAST(:rec AS jsonb) WHERE id = :id "
                "AND review_status = 'approved' "
                "AND approval_fingerprint IS NOT DISTINCT FROM :fp"),
                {"id": t.id, "rec": json.dumps(rec), "fp": t.row["approval_fingerprint"]},
            )).rowcount
        else:
            before = (await conn.execute(text(
                "SELECT approved_languages FROM questions WHERE id = :id FOR UPDATE"),
                {"id": t.question_id})).scalar_one()
            rec = _record(t, actor, at, plan.max_words,
                          approved_languages_before=list(before or []))
            n = (await conn.execute(text(
                "UPDATE question_translations SET status = 'pending', verification = "
                f"verification || jsonb_build_object('{HOLD_KEY}', CAST(:rec AS jsonb)) "
                "WHERE id = :id AND status = 'approved' "
                "AND approval_fingerprint IS NOT DISTINCT FROM :fp"),
                {"id": t.id, "rec": json.dumps(rec),
                 "fp": t.row["approval_fingerprint"]},
            )).rowcount
            if n:
                # Derived index (#168 DD1): an unapproved translation leaves it.
                await conn.execute(text(
                    "UPDATE questions SET approved_languages = "
                    "array_remove(approved_languages, :lang) WHERE id = :id"),
                    {"lang": t.lang, "id": t.question_id})
        done[t.kind if n else CHANGED_SINCE_READ].append(t.id)
    return done


def _restored_languages(before: list[str], now: list[str], lang: str) -> list[str]:
    """`now` plus `lang`, in the order the hold found (exact when nothing else
    changed in between; languages added since keep their place at the end)."""
    want = set(now) | {lang}
    return [x for x in before if x in want] + [x for x in now if x not in before]


@dataclass
class ReleaseResult:
    released: dict[str, list[str]] = field(
        default_factory=lambda: {"question": [], "translation": []}
    )
    # (kind, id, why) for held rows that stay held.
    kept: list[tuple[str, str, str]] = field(default_factory=list)


async def release(
    conn: Any, languages: Sequence[str] | None = None, *, execute: bool
) -> ReleaseResult:
    """Undo the hold for every held text whose text is unchanged since."""
    result = ReleaseResult()
    rows = (await conn.execute(text(
        "SELECT id, coalesce(language, 'en') AS lang, reviewed_by, approval_revoked AS rec, "
        "question_approval_fingerprint(coalesce(reviewed_by, ''), question, possible_answers, "
        "correct_answer, headline_answer, explanation) AS fp_now FROM questions "
        "WHERE review_status = 'pending_review' AND approval_revoked->>'kind' = :kind"),
        {"kind": HOLD_KIND})).mappings().all()
    for r in rows:
        if languages and r["lang"] not in languages:
            continue
        rec = r["rec"]
        if r["fp_now"] != rec.get("approval_fingerprint") or r["reviewed_by"] != rec.get("approved_by"):
            result.kept.append(("question", str(r["id"]), TEXT_CHANGED))
            continue
        if execute:
            prev = rec.get("previous_approval_revoked")
            await conn.execute(text(
                "UPDATE questions SET review_status = 'approved', "
                "approval_revoked = CAST(:prev AS jsonb) WHERE id = :id "
                "AND review_status = 'pending_review' AND approval_revoked->>'kind' = :kind"),
                # None -> SQL NULL (not a JSON null), as the column was before.
                {"id": r["id"], "kind": HOLD_KIND,
                 "prev": None if prev is None else json.dumps(prev)})
        result.released["question"].append(str(r["id"]))

    src = ", ".join(f"q.{c} AS src_{c}" for c in TRANSLATED_SOURCE_FIELDS)
    rows = (await conn.execute(text(
        "SELECT t.id, t.question_id, t.language AS lang, t.source_hash, "
        f"t.verification->'{HOLD_KEY}' AS rec, q.approved_languages, "
        f"question_approval_fingerprint(:gate, t.question, t.possible_answers, "
        f"to_jsonb(t.correct_answer), t.headline_answer, t.explanation) AS fp_now, {src} "
        "FROM question_translations t JOIN questions q ON q.id = t.question_id "
        f"WHERE t.status = 'pending' AND t.verification ? '{HOLD_KEY}'"),
        {"gate": TRANSLATION_GATE})).mappings().all()
    for r in rows:
        if languages and r["lang"] not in languages:
            continue
        rec = r["rec"]
        source = {c: r[f"src_{c}"] for c in TRANSLATED_SOURCE_FIELDS}
        if r["fp_now"] != rec.get("approval_fingerprint"):
            result.kept.append(("translation", str(r["id"]), TEXT_CHANGED))
            continue
        if source_hash_for(source) != r["source_hash"]:
            result.kept.append(("translation", str(r["id"]), SOURCE_CHANGED))
            continue
        if execute:
            await conn.execute(text(
                "UPDATE question_translations SET status = 'approved', "
                f"verification = verification - '{HOLD_KEY}' "
                "WHERE id = :id AND status = 'pending'"),
                {"id": r["id"]})
            now = (await conn.execute(text(
                "SELECT approved_languages FROM questions WHERE id = :id FOR UPDATE"),
                {"id": r["question_id"]})).scalar_one()
            await conn.execute(text(
                "UPDATE questions SET approved_languages = :langs WHERE id = :id"),
                {"id": r["question_id"], "langs": _restored_languages(
                    rec.get("approved_languages_before") or [], list(now or []), r["lang"])})
        result.released["translation"].append(str(r["id"]))
    return result


async def live_play_refs(conn: Any, plan: HoldPlan) -> dict[str, Any]:
    """Fixed sets that already name a long text: daily challenge sets, shared
    quiz links, and the players' asked-question memory (#256)."""
    held_q = plan.long_question_ids()
    held_tr = {(t.question_id, t.lang) for t in plan.long if t.kind == "translation"}

    def hits(ids: list, lang: str | None) -> list[str]:
        return [i for i in ids if i in held_q or (i, lang) in held_tr]

    out: dict[str, Any] = {}
    exists = await conn.scalar(text("SELECT to_regclass('daily_challenge_sets') IS NOT NULL"))
    if not exists:
        return out
    daily = (await conn.execute(text(
        "SELECT language, challenge_date, question_ids FROM daily_challenge_sets"))).all()
    out["daily_sets"] = [
        {"language": lang, "date": str(d), "held": hits(ids, lang)}
        for lang, d, ids in daily if hits(ids, lang)
    ]
    out["daily_sets_today_or_later"] = [
        s for s in out["daily_sets"] if s["date"] >= datetime.now(UTC).date().isoformat()
    ]
    shared = (await conn.execute(text(
        "SELECT token, kind, language, created_at, question_ids FROM shared_quizzes "
        "WHERE pack_id IS NULL"))).all()
    out["shared_quizzes"] = [
        {"kind": k, "language": lang, "created_at": str(c), "held": hits(ids, lang),
         "questions": len(ids)}
        for _tok, k, lang, c, ids in shared if hits(ids, lang)
    ]
    asked = (await conn.execute(text("SELECT subject_id, question_id FROM asked_questions"))).all()
    out["asked_rows_naming_held_question"] = sum(1 for _s, q in asked if q in held_q)
    return out
