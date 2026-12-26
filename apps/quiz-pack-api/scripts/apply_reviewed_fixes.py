#!/usr/bin/env python3
"""Write reviewed text fixes through the #238 gates (core: `app.corpus.reviewed_fixes`).

    # Dry run (default): eligibility and deterministic guards; no model call, no write
    python scripts/apply_reviewed_fixes.py --fixes-file fixes.json --database-url URL

    python scripts/apply_reviewed_fixes.py --fixes-file fixes.json --database-url URL \\
        --reason language_fix --applied-by NAME --out done.jsonl \\
        --factcheck subscription --paid-sample 0 --execute

Fixes file: `{"fixes": [{"id", "field", "old", "new"}]}`. Resumable: questions with a
final state in --out are skipped. --execute needs OPENAI_API_KEY (search vectors).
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

from app.image_generation.env_loader import load_env

load_env()

from app.corpus import reviewed_fixes as rf
from app.corpus.shorten_apply import openai_embedder
from app.db.engine import build_engine
from scripts.import_questions_json import (
    _gate_options,
    add_factcheck_args,
    check_factcheck_args,
)


def _done(out: Path) -> set[str]:
    """Ids with a real outcome; a check that could not run is tried again."""
    if not out.exists():
        return set()
    items = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    return {i["id"] for i in items if i["state"] != rf.EMBED_FAILED
            and "unchecked" not in str(i.get("why"))}


async def _run(args: argparse.Namespace) -> int:
    fixes = json.loads(Path(args.fixes_file).read_text())["fixes"]
    embed = None
    if args.execute:
        if not (args.applied_by and args.reason and args.out):
            print("--execute needs --applied-by, --reason and --out")
            return 2
        if not os.getenv("OPENAI_API_KEY"):
            print("OPENAI_API_KEY not set: the new texts need new search vectors")
            return 2
        done = _done(Path(args.out))
        fixes = [f for f in fixes if str(f["id"]) not in done]
        embed = openai_embedder()

    def save(items: list[dict]) -> None:
        with Path(args.out).open("a") as fh:
            for item in items:
                keep = {k: v for k, v in item.items() if k != "read"}
                fh.write(json.dumps(keep, ensure_ascii=False) + "\n")

    engine = build_engine(args.database_url)
    try:
        items = await rf.apply_reviewed_fixes(
            engine, fixes, actor=args.applied_by or "", reason=args.reason or "",
            execute=args.execute, gate_options=_gate_options(args), embed=embed,
            on_chunk=save if args.execute else lambda items: None)
    finally:
        await engine.dispose()
    for item in items:
        if item["state"] not in (rf.READY, rf.APPLIED):
            print(f"  {item['id']} {item['state']} {item.get('why') or ''}")
    print(dict(Counter(i["state"] for i in items)))
    return 0


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fixes-file", required=True)
    p.add_argument("--database-url", required=True)
    p.add_argument("--reason", help="Recorded with every edit, e.g. language_fix.")
    p.add_argument("--applied-by")
    p.add_argument("--out", help="Outcomes, one JSON line per question; also the resume state.")
    add_factcheck_args(p)
    p.add_argument("--execute", action="store_true", help="Default is a dry run.")
    args = p.parse_args()
    check_factcheck_args(p, args)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
