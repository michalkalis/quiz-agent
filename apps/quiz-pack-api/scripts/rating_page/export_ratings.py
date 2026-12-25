#!/usr/bin/env python3
"""Download the canonical ratings store as JSONL (issue #154).

Thin wrapper over `GET /v1/ratings/export`: one line per rating with every
column plus `score_normalized_10`, which is what makes 1–5 historical rounds
(#156) and current 1–10 rounds comparable in one analysis.

Exporting is the moment ratings start being processed, so the caller says what
happens to the round (#266): `--close-batch` ends it first, which kills its link
and makes the export final; `--keep-open` takes a snapshot while rating goes on.

Usage:
    python export_ratings.py --base-url http://localhost:8003 --out ratings.jsonl \
                             --close-batch BATCH_ID

`ADMIN_API_KEY` comes from the environment or the repo `.env`.
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.rating_page.links import admin_key


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://localhost:8003")
    ap.add_argument("--admin-key", default=None,
                    help="defaults to ADMIN_API_KEY from the environment / .env")
    ap.add_argument("--out", type=Path,
                    default=Path(
                        f"ratings-{datetime.now(timezone.utc).date().isoformat()}.jsonl"
                    ))
    after = ap.add_mutually_exclusive_group(required=True)
    after.add_argument("--close-batch", action="append", default=[], metavar="BATCH_ID",
                       help="end this round before exporting (repeatable)")
    after.add_argument("--keep-open", action="store_true",
                       help="snapshot only; every rater link keeps working")
    args = ap.parse_args()

    api = args.base_url.rstrip("/") + "/v1/ratings"
    headers = {"X-Admin-Key": admin_key(args.admin_key)}
    for batch_id in args.close_batch:
        closed = httpx.post(
            f"{api}/batches/{batch_id}/close", headers=headers, timeout=60.0
        )
        if closed.status_code != 200:
            raise SystemExit(
                f"closing {batch_id} failed: {closed.status_code} {closed.text}"
            )
        print(f"closed batch {batch_id}")

    with httpx.stream(
        "GET", f"{api}/export", headers=headers, timeout=120.0
    ) as resp:
        if resp.status_code != 200:
            resp.read()
            raise SystemExit(f"export failed: {resp.status_code} {resp.text}")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as fh:
            for chunk in resp.iter_text():
                fh.write(chunk)

    lines = sum(1 for line in args.out.read_text(encoding="utf-8").splitlines() if line.strip())
    print(f"wrote {args.out} — {lines} ratings")


if __name__ == "__main__":
    main()
