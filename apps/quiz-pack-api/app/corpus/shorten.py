"""Shorten existing questions under the plain-stem rule (#261 — plain, direct questions).

Founder 2026-12-13: every existing adult question text that breaks the rule
(`craft_guards.plain_stem_reason`: one sentence <= 18 words, or a short context
+ the question, two sentences <= 22 words) is rewritten, longest first, and
checked again before it plays in the App Store version. This module is the
deterministic half: which texts (`plan_texts`) and whether a rewrite may go on
to the gates (`post_check_reasons`). The model calls live in `shorten_llm`,
the write in `shorten_apply`.

A work item is one text: a question row (en, or native sk/cs/uk) or a stored
sk/cs translation. A translation whose English parent itself breaks the rule is
not shortened on its own (`AFTER_PARENT`): the parent's new text stales it, and
it is translated again from the short parent (the later translation step).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import text

from app.corpus.overlong_hold import HOLD_KEY, HOLD_KIND, word_count
from app.corpus.text_edit import VISIBLE_FIELDS, approval_fingerprint
from app.scoring import craft_guards as cg

PROMPT_VERSION = "shorten-2026-12-13c"
# Work-item states (the work list carries one per item).
PLANNED = "planned"
AFTER_PARENT = "after_parent"  # re-translate from the shortened English parent
CANNOT = "cannot_shorten"
POSTCHECK_FAILED = "postcheck_failed"
VERIFY_FAILED = "verify_failed"
VERIFIED = "verified"
ERROR = "error"  # unusable model reply; the next run retries it
REWRITABLE = (PLANNED, ERROR)
RETRYABLE = (POSTCHECK_FAILED, VERIFY_FAILED)  # one more try with the rejection reason
MAX_ATTEMPTS = 2
# The sk/cs language gate's hold reason (gates-v2, `apply` writes it to the item).
LANGUAGE_HOLD = "gates_v2=language_fail"


def redo_wanted(item: Mapping[str, Any]) -> bool:
    """A verified rewrite made under an older prompt that is not written yet
    (never applied, or only dry-run), or that the language gate held: nothing
    of it is in the database, so it may be rewritten again. Never an applied
    text, never a real fact-check verdict, and never twice under one prompt
    version (a redo is one fresh try, not a loop on the subscription)."""
    if item["state"] != VERIFIED:
        return False
    if (item.get("rewrite_meta") or {}).get("prompt_version") == PROMPT_VERSION:
        return False
    return item.get("apply") in (None, "would_gate") or str(
        item.get("gate_reason") or "").startswith(LANGUAGE_HOLD)


def wants_rewrite(
    item: Mapping[str, Any], retry_failed: bool = False, redo_verified: bool = False
) -> bool:
    """Resumable: only texts not finished yet (a failed one only on request,
    a verified unwritten one only on `redo_verified`)."""
    if item["state"] in REWRITABLE:
        return True
    if redo_verified and redo_wanted(item):
        return True
    return (retry_failed and item["state"] in RETRYABLE
            and item.get("attempts", 1) < MAX_ATTEMPTS)

_ADULT = (
    "q.pack_id IS NULL AND q.age_band IS NULL "
    "AND coalesce(q.category, '') NOT LIKE 'family-%'"
)
_HELD_Q = "(q.review_status = 'pending_review' AND q.approval_revoked->>'kind' = :kind)"
_QUESTIONS_SQL = text(
    "SELECT q.id, q.id AS question_id, coalesce(q.language, 'en') AS lang, q.category, "
    "q.type, q.question, q.possible_answers, q.correct_answer, q.alternative_answers, "
    "q.headline_answer, q.explanation, q.source_url, q.source_excerpt, "
    f"q.review_status AS status, {_HELD_Q} AS held "
    f"FROM questions q WHERE {_ADULT} AND (q.review_status = 'approved' OR {_HELD_Q})"
)
_TRANSLATIONS_SQL = text(
    "SELECT t.id, t.question_id, t.language AS lang, q.category, q.type, t.question, "
    "t.possible_answers, t.correct_answer, t.alternative_answers, t.headline_answer, "
    "t.explanation, q.source_url, q.source_excerpt, t.status, "
    f"(t.verification ? '{HOLD_KEY}') AS held, "
    "q.question AS src_question, q.explanation AS src_explanation "
    "FROM question_translations t JOIN questions q ON q.id = t.question_id "
    f"WHERE coalesce(q.language, 'en') = 'en' AND {_ADULT} "
    f"AND (q.review_status = 'approved' OR {_HELD_Q}) "
    f"AND (t.status = 'approved' OR (t.status = 'pending' AND t.verification ? '{HOLD_KEY}'))"
)
_ITEM_FIELDS = (
    "question_id", "lang", "category", "type", "question", "possible_answers",
    "correct_answer", "alternative_answers", "headline_answer", "explanation",
    "source_url", "source_excerpt", "status", "held", "src_question", "src_explanation",
)


def read_fingerprint(row: Mapping[str, Any]) -> str:
    """Hash of the visible text as read (no gate): apply writes only over it."""
    return approval_fingerprint("", {n: row.get(n) for n in VISIBLE_FIELDS})


def _item(kind: str, row: Mapping[str, Any]) -> dict[str, Any]:
    item = {"key": f"{kind}:{row['id']}", "kind": kind, "id": str(row["id"])}
    for name in _ITEM_FIELDS:
        value = row.get(name)
        item[name] = str(value) if name == "question_id" else value
    item["alternative_answers"] = list(item["alternative_answers"] or [])
    item["held"] = bool(item["held"])
    item["words"] = word_count(item["question"])
    item["rule"] = cg.plain_stem_reason(item["question"])
    item["read_fingerprint"] = read_fingerprint(row)
    item["state"] = PLANNED
    if kind == "translation" and cg.plain_stem_reason(item["src_question"]):
        item["state"] = AFTER_PARENT
    return item


def order_and_pick(
    items: list[dict[str, Any]], quota: Mapping[str, int] | None = None
) -> list[dict[str, Any]]:
    """Held texts first, then longest first; `quota` caps items per language."""
    items = sorted(items, key=lambda i: (not i["held"], -i["words"], i["key"]))
    if not quota:
        return items
    taken: dict[str, int] = {}
    out = []
    for i in items:
        if i["lang"] in quota and taken.get(i["lang"], 0) < quota[i["lang"]]:
            taken[i["lang"]] = taken.get(i["lang"], 0) + 1
            out.append(i)
    return out


async def plan_texts(
    conn: Any,
    *,
    languages: Sequence[str] | None = None,
    kinds: Sequence[str] = ("question", "translation"),
    held_only: bool = False,
) -> list[dict[str, Any]]:
    """Every adult text that breaks the rule (read only), unordered."""
    out = []
    for kind, sql in (("question", _QUESTIONS_SQL), ("translation", _TRANSLATIONS_SQL)):
        if kind not in kinds:
            continue
        for r in (await conn.execute(sql, {"kind": HOLD_KIND})).mappings().all():
            row = dict(r)
            if languages and row["lang"] not in languages:
                continue
            if held_only and not row["held"]:
                continue
            if cg.plain_stem_reason(row["question"]) is None:
                continue
            out.append(_item(kind, row))
    return out


# ---- deterministic post-checks ------------------------------------------------

_TOKEN_RE = re.compile(r"[^\W_]+")
_NUMBER_RE = re.compile(r"\d+")
_SENTENCE_START_RE = re.compile(r"(?:^|[.!?…:]\s+|[\"“„«(]\s*)([^\W\d_][\w'’-]*)")
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")


def fold(value: str) -> str:
    """Case- and accent-insensitive form for comparisons."""
    decomposed = unicodedata.normalize("NFKD", value or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _names(stem: str) -> set[str]:
    """Capitalised words that do not start a sentence: names, titles, places."""
    starts = {m.start(1) for m in _SENTENCE_START_RE.finditer(stem or "")}
    return {
        fold(m.group(0))
        for m in _TOKEN_RE.finditer(stem or "")
        if m.group(0)[0].isupper() and m.start() not in starts
    }


def _in_pool(token: str, pool: set[str]) -> bool:
    """Exact, or the same stem for inflected names (sk/cs: Praha/Prahe, Duna/Duny)."""
    if token in pool:
        return True
    if len(token) < 4:
        return False
    for other in pool:
        k = max(3, min(len(token), len(other)) - 2)
        if len(other) >= 4 and other[:k] == token[:k]:
            return True
    return False


def _new_facts(new: str, pool_text: str) -> list[str]:
    """Numbers and names in `new` that `pool_text` does not contain."""
    pool_numbers = set(_NUMBER_RE.findall(pool_text))
    pool_tokens = {fold(t) for t in _TOKEN_RE.findall(pool_text)}
    added = [n for n in _NUMBER_RE.findall(new) if n not in pool_numbers]
    added += sorted(n for n in _names(new) if not _in_pool(n, pool_tokens))
    return added


def _answers(item: Mapping[str, Any]) -> list[str]:
    correct = item.get("correct_answer")
    values = correct if isinstance(correct, list) else [correct]
    options = item.get("possible_answers") or {}
    out = [str(options.get(v, v)) for v in values if v]
    out += [str(a) for a in item.get("alternative_answers") or []]
    return [re.sub(r"\s*\(.*?\)", "", a).strip() for a in out]


def _leaks(item: Mapping[str, Any], new: str) -> bool:
    if cg.true_false_key(item.get("correct_answer"), item.get("possible_answers")):
        return False
    old, new_f = fold(item["question"]), fold(new)
    for answer in _answers(item):
        a = fold(answer)
        pattern = rf"(?<!\w){re.escape(a)}(?!\w)"
        if len(a) >= 3 and re.search(pattern, new_f) and not re.search(pattern, old):
            return True
    stem = item["question"], item.get("correct_answer"), item.get("possible_answers")
    was = cg.stem_leak_reason(*stem)
    now = cg.stem_leak_reason(new, item.get("correct_answer"), item.get("possible_answers"))
    return now is not None and was is None


def _same_answer(item: Mapping[str, Any], echoed: Any) -> bool:
    correct = item.get("correct_answer")
    accepted = {fold(str(correct))}
    if isinstance(correct, list):
        accepted |= {fold(str(c)) for c in correct} | {fold(", ".join(map(str, correct)))}
    if isinstance(echoed, list):
        echoed = echoed[0] if len(echoed) == 1 else ", ".join(map(str, echoed))
    return echoed is not None and fold(str(echoed)).strip() in accepted


def _script_reason(lang: str, old: str, new: str) -> str | None:
    letters = [c for c in new if c.isalpha()]
    cyr = sum(1 for c in letters if _CYRILLIC.match(c)) / max(1, len(letters))
    if (lang == "uk") != (cyr >= 0.5):
        return "script_changed"
    if lang in ("sk", "cs") and fold(old) != old.casefold() and fold(new) == new.casefold():
        return "diacritics_lost"  # sk/cs text without one accent: likely English
    return None


def post_check_reasons(item: Mapping[str, Any], rewrite: Mapping[str, Any]) -> list[str]:
    """Why a rewrite may not go to verification (empty list = it may)."""
    new_q = (rewrite.get("question") or "").strip()
    new_e = (rewrite.get("explanation") or "").strip()
    old_q, old_e = item["question"], item.get("explanation") or ""
    if not new_q:
        return ["empty_question"]
    reasons = []
    if (rule := cg.plain_stem_reason(new_q)) is not None:
        reasons.append(f"rule:{rule}")
    if word_count(new_q) >= word_count(old_q):
        reasons.append("not_shorter")
    if not _same_answer(item, rewrite.get("correct_answer")):
        reasons.append("answer_changed")
    if _leaks(item, new_q):
        reasons.append("answer_in_question")
    if (why := _script_reason(item["lang"], old_q, new_q)) is not None:
        reasons.append(why)
    reference = " ".join(
        str(item.get(k) or "") for k in ("src_question", "src_explanation")
    )
    if added := _new_facts(new_q, f"{old_q} {old_e} {reference}"):
        reasons.append("new_fact_in_question:" + ",".join(added))
    if new_e != old_e.strip():
        if cg.explanation_sentence_count(new_e) > cg.EXPLANATION_MAX_SENTENCES:
            reasons.append("explanation_too_long")
        # The explanation is read after the answer: naming it adds no fact.
        answers = " ".join(_answers(item))
        pool = f"{old_q} {old_e} {item.get('source_excerpt') or ''} {reference} {answers}"
        if added := _new_facts(new_e, pool):
            reasons.append("new_fact_in_explanation:" + ",".join(added))
    return reasons
