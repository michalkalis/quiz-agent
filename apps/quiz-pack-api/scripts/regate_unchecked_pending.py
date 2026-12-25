#!/usr/bin/env python3
"""Re-gate pending questions whose fact-check never ran (#238 — question QA gates).

The importer skips ids already in the database, so a row inserted while the
fact-check could not run (`factcheck_unchecked`, e.g. 2026-12-09 with the
OpenAI account out of credit) never gets its check. This runs gates-v2 on
exactly those rows, with the importer's fact-check choices, and approves a
pass the way the importer does. Core: ``app.corpus.regate``.

Usage
-----
::

    # Dry run (default): list what would be checked; no gate call, no write
    python scripts/regate_unchecked_pending.py --database-url "$PROD_DATABASE_URL"

    # Opus on the subscription approves, gpt-5-mini spot-checks 10 %
    python scripts/regate_unchecked_pending.py --database-url "$PROD_DATABASE_URL" \\
        --factcheck subscription --paid-sample 0.1 --execute

    # Dry run that also takes rows without any gates record, limited to ids
    python scripts/regate_unchecked_pending.py --database-url "$PROD_DATABASE_URL" \\
        --include-ungated --ids-file ids.txt
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.image_generation.env_loader import load_env

load_env()

from app.corpus.regate import RegateResult, regate_unchecked_pending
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


def _read_ids(path: str | None) -> list[str] | None:
    if path is None:
        return None
    return [line.strip() for line in Path(path).read_text().splitlines() if line.strip()]


def _print_summary(result: RegateResult, args: argparse.Namespace, execute: bool) -> None:
    print(f"Selected (pending, fact-check unchecked): {len(result.selected)}")
    if args.include_ungated:
        print(f"  of which selected because of --include-ungated "
              f"(no gates record): {result.ungated_selected}")
    if not execute:
        for q in result.selected:
            record = (q.generation_metadata.extra if q.generation_metadata else {}).get("gates_v2")
            reasons = (record or {}).get("reasons") or ["no gates record"]
            print(f"  {q.id}  {q.language}  {reasons[0]}  {q.question[:70]}")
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


async def _run(args: argparse.Namespace) -> int:
    execute = bool(args.execute)
    if args.database_url:
        engine = create_async_engine(normalize_async_url(args.database_url), future=True)
    else:
        engine = default_engine
    try:
        result = await regate_unchecked_pending(
            engine,
            execute=execute,
            ids=_read_ids(args.ids_file),
            tag=args.tag,
            language=args.language,
            limit=args.limit,
            gate_options=_gate_options(args),
            include_ungated=args.include_ungated,
        )
    finally:
        if args.database_url:
            await engine.dispose()
    _print_summary(result, args, execute)
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Run gates-v2 again on pending questions whose fact-check never ran.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--database-url",
                        help="Postgres URL. Defaults to app.config.Settings.")
    parser.add_argument("--ids-file", help="Only these question ids (one per line).")
    parser.add_argument("--tag", help="Only rows carrying this tag.")
    parser.add_argument("--language", help="Only rows in this language (e.g. en, sk).")
    parser.add_argument("--limit", type=int, help="At most this many rows.")
    parser.add_argument("--include-ungated", action="store_true",
                        help="Also take pending rows with no gates record at all "
                             "(never rows a person reviewed). Default off.")
    add_factcheck_args(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="List what would be checked; no gate call, no write (default).")
    mode.add_argument("--execute", action="store_true",
                      help="Run the gates and write each row.")
    args = parser.parse_args()
    check_factcheck_args(parser, args)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
