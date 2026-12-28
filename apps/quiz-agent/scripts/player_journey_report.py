#!/usr/bin/env python3
"""#268 — the player journey: first open, first quiz, return, purchase.

Run from apps/quiz-agent/ with DATABASE_URL set (read-only transaction):

    python scripts/player_journey_report.py OUT.html [--audience store|testers|all]

The page holds business numbers: never commit it, never print it in public CI.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.analytics.journey.load import load
from app.analytics.journey.metrics import build
from app.analytics.journey.render import page


async def _main(args) -> None:
    from app.db.engine import get_sessionmaker

    async with get_sessionmaker()() as session:
        data = await load(session, args.audience)
    html = page(build(data, datetime.now(UTC)), args.audience)
    args.out.write_text(html, encoding="utf-8")
    print(f"written: {args.out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--audience", choices=("store", "testers", "all"), default="store")
    asyncio.run(_main(ap.parse_args()))


if __name__ == "__main__":
    main()
