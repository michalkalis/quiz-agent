#!/usr/bin/env python3
"""Fix the wording of language-held questions and gate them again (#238 — question QA gates).

Rows that gates-v2 held only because the language gate failed stay
`pending_review` for ever. This applies a reviewed wording fix to the stored
text (`text_edit.write_question_text`, reason `language_fix`), runs gates-v2
again on the corrected text and approves a pass the way the importer does.
Core: ``app.corpus.regate_language``.

Fixes file (JSON; other top-level keys are ignored); `new` is the whole new
value of the field. Optional `no_change`: false alarms, re-gated unchanged::

    {"fixes": [{"id": "<uuid>", "field": "question", "new": "..."}],
     "no_change": [{"id": "<uuid>", "reason": "..."}]}

Usage
-----
::

    # Dry run (default): rows and fields that would change; no gate call, no write
    python scripts/regate_language_held.py --fixes-file fixes.json \\
        --database-url "$PROD_DATABASE_URL"

    python scripts/regate_language_held.py --fixes-file fixes.json \\
        --database-url "$PROD_DATABASE_URL" --factcheck subscription \\
        --paid-sample 0.1 --execute
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.image_generation.env_loader import load_env

load_env()

from app.corpus.regate_language import LanguageRegateResult, regate_language_held
from app.db import engine as default_engine
from app.db import normalize_async_url
from app.scoring.machine_approval import GATE_VERSION
from scripts.import_questions_json import (
    SUBSCRIPTION,
    _gate_options,
    add_factcheck_args,
    check_factcheck_args,
)
from sqlalchemy.ext.asyncio import create_async_engine


def _read_fixes(path: str) -> tuple[list[dict], list[dict]]:
    data = json.loads(Path(path).read_text())
    fixes, no_change = data.get("fixes", []), data.get("no_change", [])
    for fix in fixes:
        if not {"id", "field", "new"} <= set(fix):
            raise SystemExit(f"fix needs id, field and new: {fix}")
    for item in no_change:
        if not {"id", "reason"} <= set(item):
            raise SystemExit(f"no_change needs id and reason: {item}")
    return fixes, no_change


def _print_summary(result: LanguageRegateResult, args: argparse.Namespace, execute: bool) -> None:
    print(f"Selected (pending, language-held, with a valid fix): {len(result.selected)}")
    for qid, why in result.rejected:
        print(f"  REJECTED {qid}: {why}")
    if not execute:
        for q in result.selected:
            fields = ", ".join(result.changes[q.id]) or "(re-check, text unchanged)"
            print(f"  {q.id}  {q.language}  fields: {fields}")
        print("Dry run: no gate call, no write. Re-run with --execute.")
        return
    print(f"gates-v2 checked:          {result.checked}, approved {result.approved} "
          f"(reviewed_by={GATE_VERSION!r}), fact-check spend "
          f"${result.factcheck_cost_cents / 100:.2f}")
    pending = sum(result.pending_reasons.values())
    print(f"  still pending_review:    {pending}")
    for reason, count in sorted(result.pending_reasons.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"    {count:>5}  {reason}")
    if args.factcheck == SUBSCRIPTION:
        s = result.spot_checks
        print(f"subscription fact-check:   spot checks run {s['run']} / agreed "
              f"{s['agreed']} / disagreed {s['disagreed']} / skipped {s['skipped']}; "
              f"paid spend ${result.factcheck_cost_cents / 100:.2f}")
    elif result.budget_reached:
        print(f"MONTHLY FACT-CHECK BUDGET REACHED: {result.budget_reached} "
              "row(s) left pending_review unchecked")
    print(f"re-checked unchanged:      {result.unchanged_checked}, "
          f"approved {result.unchanged_approved}")
    print(f"rejected fixes:            {len(result.rejected)}")


async def _run(args: argparse.Namespace) -> int:
    execute = bool(args.execute)
    if args.database_url:
        engine = create_async_engine(normalize_async_url(args.database_url), future=True)
    else:
        engine = default_engine
    try:
        fixes, no_change = _read_fixes(args.fixes_file)
        result = await regate_language_held(
            engine,
            fixes,
            no_change=no_change,
            execute=execute,
            limit=args.limit,
            gate_options=_gate_options(args),
        )
    finally:
        if args.database_url:
            await engine.dispose()
    _print_summary(result, args, execute)
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Fix the wording of language-held questions and run gates-v2 again.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--fixes-file", required=True,
                        help='JSON {"fixes": [{"id", "field", "new"}]}.')
    parser.add_argument("--database-url",
                        help="Postgres URL. Defaults to app.config.Settings.")
    parser.add_argument("--limit", type=int, help="At most this many rows.")
    add_factcheck_args(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="List what would change; no gate call, no write (default).")
    mode.add_argument("--execute", action="store_true",
                      help="Fix the text, run the gates and write each row.")
    args = parser.parse_args()
    check_factcheck_args(parser, args)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
