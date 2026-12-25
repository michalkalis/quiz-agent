#!/usr/bin/env python3
"""Repair questions pulled for a claim in the explanation (#238 — question QA gates).

Takes the questions the 2026-12 subscription fact-check pulled only for a
claim in the explanation, removes the disputed claim, runs the approval guards
and gates-v2 on the new text and approves a pass. Core: ``app.corpus.repair_pulled``.

Subscription only: the rewrite, the language gate and the fact-check run on
Opus over the Claude subscription; paid keys are blanked, no paid spot check.

Resumable: one JSON line per finished row is appended to --out; ids already
there are skipped.

    # Dry run (default): how many rows would be repaired; no model call, no write
    python scripts/repair_pulled_explanations.py --database-url "$PROD_DATABASE_URL" --out work.jsonl

    python scripts/repair_pulled_explanations.py --database-url "$PROD_DATABASE_URL" \\
        --out work-sk.jsonl --language sk --execute
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAID_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
)


def subscription_only() -> None:
    """Before any app import: nothing here may reach a paid API."""
    for key in PAID_KEYS:
        os.environ[key] = ""
    os.environ["LLM_GATEWAY"] = "session"


def done_ids(out: Path) -> frozenset[str]:
    if not out.exists():
        return frozenset()
    ids = set()
    for line in out.open():
        try:
            item = json.loads(line)
            if item.get("state"):
                ids.add(item["id"])
        except (ValueError, KeyError):  # a torn last line from a kill: redo that id
            continue
    return frozenset(ids)


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--database-url", required=True)
    ap.add_argument(
        "--out", required=True, help="work list (JSON lines), also the resume state"
    )
    ap.add_argument("--language", choices=("en", "sk", "cs"))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids-file")
    ap.add_argument("--actor", default="repair-pulled-238")
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )

    subscription_only()
    from app.corpus.repair_pulled import repair_pulled
    from app.db import normalize_async_url
    from sqlalchemy.ext.asyncio import create_async_engine

    out = Path(args.out)
    ids = None
    if args.ids_file:
        ids = [
            x.strip() for x in Path(args.ids_file).read_text().splitlines() if x.strip()
        ]
    engine = create_async_engine(normalize_async_url(args.database_url))
    counts: Counter[str] = Counter()

    def on_item(item: dict) -> None:
        counts[item["state"]] += 1
        with out.open("a") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
        print(
            f"{sum(counts.values())}: {item['language']} {item['state']} {item.get('reason') or ''}",
            flush=True,
        )

    try:
        items = await repair_pulled(
            engine,
            execute=args.execute,
            actor=args.actor,
            ids=ids,
            language=args.language,
            limit=args.limit,
            skip=done_ids(out),
            gate_options={"subscription_factcheck": True, "paid_sample": 0.0},
            on_item=on_item,
        )
    finally:
        await engine.dispose()
    if not args.execute:
        print(
            f"DRY RUN: {len(items)} repairable pulled row(s): {dict(Counter(i['language'] for i in items))}"
        )
    else:
        print(f"done: {dict(counts)}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
