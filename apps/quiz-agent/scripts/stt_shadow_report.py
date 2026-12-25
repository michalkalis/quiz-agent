#!/usr/bin/env python3
"""#258 — beta shadow comparison of OpenAI and Scribe answer recognition.

Run from apps/quiz-agent/ with DATABASE_URL (and, for --fill-verdicts, the
evaluator's LLM keys) set:

    python scripts/stt_shadow_report.py --fill-verdicts [--limit N] [--dry-run]
    python scripts/stt_shadow_report.py [--since 2026-12-10] [--json]

The report prints aggregates only, never transcript text (public repo, #193).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from datetime import UTC, date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from app.db.models import SttShadowPair
from quiz_shared.utils.text_normalization import normalize_text
from sqlalchemy import select
from stt_shadow_stats import (
    mcnemar_exact,
    paired_diff_ci,
    percentile,
    readiness,
)

P = SttShadowPair


# ── fill-verdicts ───────────────────────────────────────────────────────────
async def fill_verdicts(
    sessionmaker, evaluator, load_question, *, limit=None, dry_run=False
) -> dict:
    """Judge Scribe's text on rows that have none. ``load_question(qid, lang)`` ->
    Question | None. Idempotent: a judged row is never selected again."""
    todo = (P.scribe_status.in_(("ok", "empty")), P.scribe_correct.is_(None))
    stats = Counter()
    async with sessionmaker() as db:
        stats["cleared"] = len(
            (await db.execute(select(P.id).where(*todo, P.scribe_text.is_(None)))).all()
        )
        q = select(P).where(*todo, P.scribe_text.is_not(None)).order_by(P.created_at)
        rows = (await db.execute(q.limit(limit) if limit else q)).scalars().all()
        for row in rows:
            if row.scribe_empty:
                verdict, judge = False, "empty"
            elif (
                row.openai_text is not None
                and row.openai_correct is not None
                and normalize_text(row.scribe_text) == normalize_text(row.openai_text)
            ):
                verdict, judge = row.openai_correct, "same_text"
            elif row.openai_text is None:
                stats["cleared"] += 1
                continue
            else:
                question = await load_question(row.question_id, row.language)
                if question is None:
                    stats["no_question"] += 1
                    continue
                stats["llm_calls"] += 1
                if dry_run:
                    continue
                try:
                    result, _ = await evaluator.evaluate(
                        user_answer=row.scribe_text, question=question,
                        question_text=question.question,
                    )  # fmt: skip
                except Exception as exc:  # noqa: BLE001 — row stays open for a rerun
                    print(f"evaluator failed: {type(exc).__name__}", file=sys.stderr)
                    stats["errors"] += 1
                    continue
                verdict, judge = result == "correct", "evaluator"
            stats[judge] += 1
            if not dry_run:
                row.scribe_correct, row.scribe_judge = verdict, judge
        if not dry_run:
            await db.commit()
    return dict(stats)


# ── report ──────────────────────────────────────────────────────────────────
def _paired(rows) -> dict:
    b = sum(1 for r in rows if r.openai_correct and not r.scribe_correct)
    c = sum(1 for r in rows if r.scribe_correct and not r.openai_correct)
    both = sum(1 for r in rows if r.openai_correct and r.scribe_correct)
    n = len(rows)
    ci = paired_diff_ci(b, c, n)
    return {
        "n": n, "both": both, "only_openai": b, "only_scribe": c, "neither": n - both - b - c,
        "mcnemar_p": mcnemar_exact(b, c),
        "openai_lead": None if ci is None else {"diff": ci[0], "ci95": [ci[1], ci[2]]},
    }  # fmt: skip


def _rate(rows, attr) -> float | None:
    return sum(1 for r in rows if getattr(r, attr)) / len(rows) if rows else None


def build_report(rows) -> dict:
    """``rows``: SttShadowPair-like objects. Aggregates only, no texts."""
    shadow = [r for r in rows if r.scribe_source == "shadow"]
    answered = [r for r in shadow if r.scribe_status in ("ok", "empty")]
    paired = [
        r
        for r in answered
        if r.openai_correct is not None and r.scribe_correct is not None
    ]
    overall = _paired(paired)
    by_lang = {lang: _paired([r for r in paired if r.language == lang])
               for lang in sorted({r.language or "?" for r in paired})}  # fmt: skip
    users = Counter(r.user_id for r in paired)
    top = max(users.values()) / len(paired) * 100 if paired else 0.0
    o_empty, s_empty = _rate(answered, "openai_empty"), _rate(answered, "scribe_empty")
    ci = overall["openai_lead"]
    ready = readiness(
        n=overall["n"], sk=by_lang.get("sk", {}).get("n", 0), en=by_lang.get("en", {}).get("n", 0),
        discordant=overall["only_openai"] + overall["only_scribe"],
        lead_upper=None if ci is None else ci["ci95"][1],
        scribe_empty_rate=s_empty, openai_empty_rate=o_empty,
    )  # fmt: skip
    return {
        "paired": overall, "by_language": by_lang,
        "empty_rate": {"openai": o_empty, "scribe": s_empty},
        "latency_ms": {
            "openai": {"p50": percentile([r.openai_ms for r in answered if r.openai_ms is not None], 0.5),
                       "p95": percentile([r.openai_ms for r in answered if r.openai_ms is not None], 0.95)},
            "scribe": {"p50": percentile([r.scribe_ms for r in answered if r.scribe_ms is not None], 0.5),
                       "p95": percentile([r.scribe_ms for r in answered if r.scribe_ms is not None], 0.95)},
        },
        "scribe_status": dict(Counter(r.scribe_status for r in rows)),
        "users": {"distinct": len(users), "largest_share_pct": round(top, 1)},
        "readiness": ready,
    }  # fmt: skip


def _pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f} %"


def _table(p: dict) -> str:
    lead = p["openai_lead"]
    ci = "n/a" if lead is None else f"{lead['diff']*100:+.1f} pp (95 % CI {lead['ci95'][0]*100:+.1f} to {lead['ci95'][1]*100:+.1f})"  # fmt: skip
    return (f"n={p['n']}  both={p['both']}  only OpenAI={p['only_openai']}  only Scribe={p['only_scribe']}"
            f"  neither={p['neither']}\n  McNemar exact p={p['mcnemar_p']:.4f}  OpenAI lead {ci}")  # fmt: skip


def format_report(rep: dict) -> str:
    out = ["Paired (both verdicts, source=shadow):", "  " + _table(rep["paired"])]
    for lang, p in rep["by_language"].items():
        out.append(f"  [{lang}] " + _table(p))
    e, lat = rep["empty_rate"], rep["latency_ms"]
    out += [
        f"Empty rate: OpenAI {_pct(e['openai'])}  Scribe {_pct(e['scribe'])}",
        "Latency ms p50/p95: " + "  ".join(f"{k} {v['p50']}/{v['p95']}" for k, v in lat.items()),
        "Scribe status: " + ", ".join(f"{k}={v}" for k, v in sorted(rep["scribe_status"].items())),
        f"Users: {rep['users']['distinct']} distinct, largest single user {rep['users']['largest_share_pct']} % of paired rows",
    ]  # fmt: skip
    r = rep["readiness"]
    out.append("Decision readiness: " + ("READY" if r["ready"] else "not yet") + "  "
               + "  ".join(f"{k}={'ok' if v else 'NO'}" for k, v in r["checks"].items()))  # fmt: skip
    return "\n".join(out)


async def load_rows(sessionmaker, since: date | None):
    cols = [
        getattr(P, c.key)
        for c in P.__table__.columns
        if c.key not in ("openai_text", "scribe_text")
    ]
    q = select(*cols)
    if since:
        q = q.where(
            P.created_at >= datetime(since.year, since.month, since.day, tzinfo=UTC)
        )
    async with sessionmaker() as db:  # texts are never even selected
        return (await db.execute(q)).all()


def _real_question_loader():
    from app.config import get_settings
    from app.db.engine import normalize_async_url
    from app.serializers import translated_question_view
    from quiz_shared.database.pgvector_client import PgvectorQuestionStore

    store = PgvectorQuestionStore(
        database_url=normalize_async_url(get_settings().database_url)
    )

    async def load(qid, lang):
        if not qid:
            return None
        question = await store.get(qid)
        if question is None or not lang or lang == "en":
            return question
        record = (await store.get_translations([qid], lang)).get(qid)
        return None if record is None else translated_question_view(question, record)

    return load


async def _main(args) -> None:
    from app.db.engine import get_sessionmaker

    sm = get_sessionmaker()
    if args.fill_verdicts:
        from app.evaluation.evaluator import AnswerEvaluator

        stats = await fill_verdicts(sm, AnswerEvaluator(), _real_question_loader(),
                                    limit=args.limit, dry_run=args.dry_run)  # fmt: skip
        print(("DRY RUN " if args.dry_run else "") + json.dumps(stats, sort_keys=True))
        print(f"LLM calls made: {0 if args.dry_run else stats.get('llm_calls', 0)}")
        return
    rep = build_report(await load_rows(sm, args.since))
    print(json.dumps(rep, indent=2) if args.json else format_report(rep))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fill-verdicts", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--since", type=date.fromisoformat)
    ap.add_argument("--json", action="store_true")
    asyncio.run(_main(ap.parse_args()))


if __name__ == "__main__":
    main()
