#!/usr/bin/env python3
"""Rater links: keep them out of logs, and replace one that no longer works (#266).

A rater link is a secret for as long as the round is open. Scripts here run
under `tee` and their output gets committed as run evidence, so nothing prints
a link: it is written to a private file under `docs/artifacts/` (gitignored)
and only the file's path is printed.

Get a new link for a round that expired or was closed (the old link dies):
    python links.py BATCH_ID --base-url https://pack.trubbo.app --rater michal

`ADMIN_API_KEY` comes from the environment or the repo `.env`.
"""

import argparse
import os
from pathlib import Path
from urllib.parse import quote

import httpx

LINKS_DIR = Path(__file__).resolve().parents[4] / "docs" / "artifacts" / "rating-links"


def admin_key(explicit: str | None) -> str:
    if explicit:
        return explicit
    try:
        from quiz_shared.paths import load_dotenv_from_ancestors

        load_dotenv_from_ancestors(Path(__file__))
    except ImportError:
        pass
    key = os.environ.get("ADMIN_API_KEY")
    if not key:
        raise SystemExit(
            "ADMIN_API_KEY not set — put it in the repo .env or pass --admin-key."
        )
    return key


def save_links(base_url: str, created: dict, raters: list[str]) -> Path:
    """Write one ready-to-open URL per rater; returns the private file."""
    LINKS_DIR.mkdir(parents=True, exist_ok=True)
    path = LINKS_DIR / f"{created['batch_id']}.txt"
    path.touch(mode=0o600, exist_ok=True)
    path.write_text(
        "".join(
            f"{base_url}/web/rate/{created['link_token']}?rater={quote(rater)}\n"
            for rater in raters or ["<name>"]
        ),
        encoding="utf-8",
    )
    return path


def report_links(base_url: str, created: dict, raters: list[str]) -> None:
    path = save_links(base_url, created, raters)
    print(f"\nrater links (secret, never commit): {path}")
    print(f"they work until {created['link_expires_at']} or until the round is closed")


def add_link_args(ap: argparse.ArgumentParser) -> None:
    """Flags shared with `publish_batch.py`."""
    ap.add_argument("--base-url", default="http://localhost:8003",
                    help="quiz-pack-api base URL (local or prod)")
    ap.add_argument("--admin-key", default=None,
                    help="defaults to ADMIN_API_KEY from the environment / .env")
    ap.add_argument("--rater", action="append", default=[],
                    help="write a ready-to-send URL for this rater (repeatable)")
    ap.add_argument("--expires-in-days", type=int, default=14,
                    help="how long the link works (1-60)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("batch_id")
    add_link_args(ap)
    args = ap.parse_args()

    base = args.base_url.rstrip("/")
    resp = httpx.post(
        f"{base}/v1/ratings/batches/{args.batch_id}/link",
        json={"expires_in_days": args.expires_in_days},
        headers={"X-Admin-Key": admin_key(args.admin_key)},
        timeout=60.0,
    )
    if resp.status_code != 200:
        raise SystemExit(f"new link failed: {resp.status_code} {resp.text}")
    report_links(base, resp.json(), args.rater)


if __name__ == "__main__":
    main()
