#!/usr/bin/env python3
"""Hold overlong questions out of the App Store version (#261 — plain, direct questions).

Every approved adult text served to players (own-language `questions` rows and
approved `question_translations` rows) longer than `--max-words` whitespace
tokens leaves the App Store version until it is shortened and checked again;
TestFlight keeps the held question rows (they are `pending_review`). Kids/family
and pack rows are never touched. Core and the exact rules:
``app.corpus.overlong_hold``.

Usage (from apps/quiz-pack-api/, prod through the SSH tunnel)::

    # Dry run (default): per language and category approved / held / remain,
    # parent/translation effects, fixed sets naming a held text; no write
    python scripts/hold_overlong_questions.py --max-words 30 \\
        --database-url "$DB" --out-dir /path/to/dir

    python scripts/hold_overlong_questions.py --max-words 30 \\
        --database-url "$DB" --applied-by "<who>" --execute

    # Undo (dry run, then write): held texts whose text is unchanged since
    python scripts/hold_overlong_questions.py --release --database-url "$DB"
    python scripts/hold_overlong_questions.py --release --database-url "$DB" --execute
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.image_generation.env_loader import load_env

load_env()

from app.corpus.overlong_hold import (
    HoldPlan,
    apply_hold,
    live_play_refs,
    plan_hold,
    release,
)
from app.db import engine as default_engine
from app.db import normalize_async_url
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

MIN_CATEGORY = 30  # a category under this many texts plays thin (founder check)


def _table(plan: HoldPlan) -> tuple[list[str], list[str]]:
    approved, held = Counter(), Counter()
    for t in plan.texts:
        approved[(t.lang, t.category)] += 1
        if t.words > plan.max_words:
            held[(t.lang, t.category)] += 1
    lines = [f"{'lang':<5}{'category':<34}{'approved':>9}{'held':>6}{'remain':>7}"]
    thin: list[str] = []
    for lang in sorted({k[0] for k in approved}):
        keys = sorted(k for k in approved if k[0] == lang)
        for key in keys:
            remain = approved[key] - held[key]
            mark = "  < 30" if remain < MIN_CATEGORY else ""
            lines.append(f"{lang:<5}{key[1]:<34}{approved[key]:>9}{held[key]:>6}{remain:>7}{mark}")
            if remain < MIN_CATEGORY:
                thin.append(f"{lang} {key[1]}: {remain} of {approved[key]}")
        a = sum(approved[k] for k in keys)
        h = sum(held[k] for k in keys)
        lines.append(f"{lang:<5}{'TOTAL':<34}{a:>9}{h:>6}{a - h:>7}")
    return lines, thin


def _report_hold(plan: HoldPlan, refs: dict) -> str:
    lines, thin = _table(plan)
    by_kind = Counter((t.kind, t.lang) for t in plan.long)
    inter = plan.interplay()
    out = [f"Hold plan: approved adult texts over {plan.max_words} words", *lines, ""]
    out.append("Held by kind: " + ", ".join(f"{k} {lang}: {n}" for (k, lang), n in sorted(by_kind.items())))
    out.append("Short translations leaving the App Store with their long English parent: "
               f"{dict(inter['pulled_with_parent'])}")
    out.append("Long translations of a short parent (App Store sk/cs then serves the parent "
               f"through the serve-time machine translation): {dict(inter['live_translation_fallback'])}")
    out.append("Categories under 30 remaining: " + ("; ".join(thin) or "none"))
    if refs:
        out.append(f"Daily challenge sets naming a held text: {len(refs['daily_sets'])} "
                   f"(today or later: {len(refs['daily_sets_today_or_later'])})")
        out.append(f"Shared quiz links naming a held text: {len(refs['shared_quizzes'])}")
        out.append("Asked-question memory rows naming a held question: "
                   f"{refs['asked_rows_naming_held_question']}")
    return "\n".join(out)


async def _run(args: argparse.Namespace) -> int:
    languages = [x.strip() for x in args.languages.split(",")] if args.languages else None
    engine = (create_async_engine(normalize_async_url(args.database_url), future=True)
              if args.database_url else default_engine)
    try:
        async with engine.begin() as conn:
            if not args.execute:
                # A dry run cannot write, whatever a later edit does here.
                await conn.execute(text("SET TRANSACTION READ ONLY"))
            if args.release:
                result = await release(conn, languages, execute=args.execute)
                verb = "Released" if args.execute else "Would release"
                print(f"{verb}: questions {len(result.released['question'])}, "
                      f"translations {len(result.released['translation'])}")
                for kind, rid, why in result.kept:
                    print(f"  KEPT HELD {kind} {rid}: {why}")
                if args.out_dir:
                    out = Path(args.out_dir)
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "released-ids.json").write_text(json.dumps(
                        {"released": result.released, "kept": result.kept}, indent=2))
                return 0
            plan = await plan_hold(conn, args.max_words, languages)
            refs = await live_play_refs(conn, plan)
            print(_report_hold(plan, refs))
            if args.out_dir:
                out = Path(args.out_dir)
                out.mkdir(parents=True, exist_ok=True)
                (out / "affected-ids.json").write_text(json.dumps({
                    "max_words": args.max_words,
                    "texts": [{"kind": t.kind, "id": t.id, "question_id": t.question_id,
                               "language": t.lang, "category": t.category, "words": t.words}
                              for t in plan.long],
                    "live_play": refs,
                }, ensure_ascii=False, indent=2, default=str))
            if not args.execute:
                print("Dry run: nothing written. Re-run with --applied-by and --execute.")
                return 0
            done = await apply_hold(conn, plan, args.applied_by or "")
            print(f"Held: questions {len(done['question'])}, translations "
                  f"{len(done['translation'])}; changed since read (left alone): "
                  f"{len(done['changed_since_read'])}")
    finally:
        if args.database_url:
            await engine.dispose()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Hold approved adult question texts over the word limit out of the App Store.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--max-words", type=int, default=30,
                        help="Hold texts with more whitespace tokens than this (default 30).")
    parser.add_argument("--languages", help="Comma list of text languages (default: all).")
    parser.add_argument("--database-url", help="Postgres URL. Defaults to app.config.Settings.")
    parser.add_argument("--applied-by", help="Who holds (recorded on every held row).")
    parser.add_argument("--out-dir", help="Write affected-ids.json (hold) or released-ids.json (release) here.")
    parser.add_argument("--release", action="store_true",
                        help="Undo the hold for held texts whose text is unchanged.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Report only (default).")
    mode.add_argument("--execute", action="store_true", help="Write.")
    args = parser.parse_args()
    if args.execute and not args.release and not (args.applied_by or "").strip():
        parser.error("--execute needs --applied-by")
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
