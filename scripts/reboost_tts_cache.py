#!/usr/bin/env python3
"""One-off repair (#263 — beta feedback 2026-12-14): re-boost speech clips that
were cached too quiet.

From 2026-12-04 until PR #1234 went live, `boost_volume` failed silently in
production, so every clip synthesized in that window was cached UNBOOSTED in
the shared R2 bucket (`questions/<hash>.opus`, `static/<file>`). They stay
quiet forever. This script runs those clips through the service's own
`boost_volume` and writes them back.

The files are named `.opus` but are MP3 (ElevenLabs/OpenAI return MP3 and
`boost_volume` decodes and re-exports `format="mp3"`); the dry run prints the
container actually found, by magic bytes. Anything else is reported as failed
and never touched.

Safety (boosting is NOT idempotent: a second pass clips the speech):
  * clips whose measured peak is already >= LOUD_PEAK_DBFS are skipped;
  * rewritten objects carry metadata `boosted=1`; marked objects are skipped;
  * rewritten objects get a new LastModified, outside the window as well;
  * the original is copied to BACKUP_PREFIX before every overwrite;
    `--restore` copies the backups back.

    python scripts/reboost_tts_cache.py                 # dry run (default)
    python scripts/reboost_tts_cache.py --apply         # write
    python scripts/reboost_tts_cache.py --restore       # undo --apply

Credentials: TTS_R2_* env, loaded from the repo `.env` like the other scripts
(`--env-file` to point elsewhere). Nothing secret is printed.
"""

from __future__ import annotations

import argparse
import io
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "quiz-agent"))

PREFIXES = ("questions/", "static/")
BACKUP_PREFIX = "tts-backup-2026-12-14/"
MARKER = "boosted"

# Peak at/above this = already loud, do not boost again. A boosted clip is
# normalized to -0.5 dBFS then +3 dB, i.e. it clips at ~0 dBFS (and MP3
# re-encoding can move it by a few tenths of a dB). An unboosted clip at -1.0
# dBFS or louder is within 1 dB of full scale: normalizing gains < 1 dB and
# the extra +3 dB would only clip it, so leaving it is the safe error.
LOUD_PEAK_DBFS = -1.0
# At/below this the clip is silence: gain maths would be infinite.
SILENT_PEAK_DBFS = -90.0

DEFAULT_SINCE = "2026-12-04T00:00:00Z"
# PR #1234 merged 13:19Z and its deploy finished a few minutes later. Clips
# after that are boosted already; the loud-skip would protect them anyway.
DEFAULT_UNTIL = "2026-12-14T13:30:00Z"


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


# ── audio ────────────────────────────────────────────────────────────────


def sniff_container(data: bytes) -> str:
    """Real container from magic bytes (the `.opus` key lies)."""
    if data[:3] == b"ID3" or (
        len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
    ):
        return "mp3"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"RIFF":
        return "wav"
    if data[4:8] == b"ftyp":
        return "mp4"
    return "unknown"


def peak_dbfs(data: bytes) -> float:
    """Peak level exactly as `boost_volume` measures it (pydub `max_dBFS`)."""
    from pydub import AudioSegment

    return float(AudioSegment.from_file(io.BytesIO(data), format="mp3").max_dBFS)


def service_boost(data: bytes) -> bytes:
    """The service's own function: the bytes that would have been cached."""
    from app.tts.service import boost_volume

    return boost_volume(data)


# ── bucket ───────────────────────────────────────────────────────────────


@dataclass
class Obj:
    key: str
    last_modified: datetime


class S3Bucket:
    """The few S3 calls the script needs (a fake implements the same four)."""

    def __init__(self, client, bucket: str) -> None:
        self._c = client
        self._b = bucket

    def list(self, prefix: str) -> Iterable[Obj]:
        token = None
        while True:
            kw = {"Bucket": self._b, "Prefix": prefix}
            if token:
                kw["ContinuationToken"] = token
            page = self._c.list_objects_v2(**kw)
            for o in page.get("Contents", []):
                yield Obj(o["Key"], o["LastModified"].astimezone(timezone.utc))
            if not page.get("IsTruncated"):
                return
            token = page["NextContinuationToken"]

    def get(self, key: str) -> tuple[bytes, dict]:
        r = self._c.get_object(Bucket=self._b, Key=key)
        return r["Body"].read(), dict(r.get("Metadata") or {})

    def put(self, key: str, data: bytes, metadata: dict) -> None:
        self._c.put_object(
            Bucket=self._b,
            Key=key,
            Body=data,
            ContentType="audio/mpeg",
            Metadata=metadata,
        )

    def copy(self, src: str, dst: str) -> None:
        # Default directive COPY: metadata travels with the object.
        self._c.copy_object(
            Bucket=self._b, Key=dst, CopySource={"Bucket": self._b, "Key": src}
        )


# ── selection ────────────────────────────────────────────────────────────


@dataclass
class Result:
    key: str
    status: str  # out_of_window | marked | loud | boost | failed
    peak_before: Optional[float] = None
    peak_after: Optional[float] = None
    boosted: Optional[bytes] = None
    container: Optional[str] = None
    error: str = ""


def in_window(obj: Obj, since: datetime, until: datetime) -> bool:
    return since <= obj.last_modified < until


def decide(
    obj: Obj,
    bucket,
    since: datetime,
    until: datetime,
    *,
    measure: Callable[[bytes], float] = peak_dbfs,
    boost: Callable[[bytes], bytes] = service_boost,
) -> Result:
    """Pure selection: never writes. `status == "boost"` carries the new bytes."""
    if not in_window(obj, since, until):
        return Result(obj.key, "out_of_window")
    try:
        data, meta = bucket.get(obj.key)
        if meta.get(MARKER):
            return Result(obj.key, "marked")
        container = sniff_container(data)
        if container != "mp3":
            return Result(
                obj.key,
                "failed",
                container=container,
                error=f"container {container}, boost_volume only decodes mp3",
            )
        before = measure(data)
        if before <= SILENT_PEAK_DBFS:
            return Result(
                obj.key, "failed", before, container=container, error="silent clip"
            )
        if before >= LOUD_PEAK_DBFS:
            return Result(obj.key, "loud", before, container=container)
        boosted = boost(data)
        if boosted == data:
            # boost_volume swallows its own errors and returns the input.
            return Result(
                obj.key,
                "failed",
                before,
                container=container,
                error="boost_volume returned the input unchanged",
            )
        after = measure(boosted)
        if after <= before:
            return Result(
                obj.key,
                "failed",
                before,
                after,
                container=container,
                error="boost did not raise the peak",
            )
        return Result(obj.key, "boost", before, after, boosted, container)
    except Exception as e:  # noqa: BLE001 — listed in the summary, run goes on
        return Result(obj.key, "failed", error=f"{type(e).__name__}: {e}")


def apply_one(res: Result, bucket) -> Result:
    """Back up the original, then overwrite with the marked boosted clip."""
    try:
        bucket.copy(res.key, BACKUP_PREFIX + res.key)
        bucket.put(res.key, res.boosted, {MARKER: "1"})
        return Result(res.key, "boosted", res.peak_before, res.peak_after)
    except Exception as e:  # noqa: BLE001
        return Result(res.key, "failed", error=f"write: {type(e).__name__}: {e}")


def run(
    bucket,
    since,
    until,
    *,
    apply: bool,
    workers: int = 8,
    measure=peak_dbfs,
    boost=service_boost,
) -> dict:
    objs = [o for p in PREFIXES for o in bucket.list(p)]
    in_win = [o for o in objs if in_window(o, since, until)]

    def one(o: Obj) -> Result:
        res = decide(o, bucket, since, until, measure=measure, boost=boost)
        if apply and res.status == "boost":
            res = apply_one(res, bucket)
        elif res.status == "boost":
            res.boosted = None  # dry run: drop the bytes
        return res

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, in_win))
    return {"listed": len(objs), "results": results}


def summarize(report: dict, apply: bool) -> tuple[str, int]:
    res: list[Result] = report["results"]
    by = lambda s: [r for r in res if r.status == s]  # noqa: E731
    todo = by("boosted") if apply else by("boost")
    failed = by("failed")
    containers: dict[str, int] = {}
    for r in res:
        if r.container:
            containers[r.container] = containers.get(r.container, 0) + 1
    med = lambda xs: f"{statistics.median(xs):.1f} dBFS" if xs else "n/a"  # noqa: E731
    lines = [
        f"mode: {'APPLY' if apply else 'DRY RUN (no writes)'}",
        f"objects listed (all prefixes): {report['listed']}",
        f"in window: {len(res)}",
        f"skipped, already marked boosted=1: {len(by('marked'))}",
        f"skipped, already loud (peak >= {LOUD_PEAK_DBFS} dBFS): {len(by('loud'))}",
        f"{'boosted' if apply else 'to boost'}: {len(todo)}",
        f"failed: {len(failed)}",
        f"containers found: {containers or 'n/a'}",
        f"median peak before (to boost): {med([r.peak_before for r in todo])}",
        f"median peak after ({'measured' if apply else 'expected, real boost in memory'}): "
        f"{med([r.peak_after for r in todo])}",
    ]
    lines.append("sample keys: " + (", ".join(r.key for r in todo[:5]) or "none"))
    for r in failed:
        lines.append(f"  FAILED {r.key}: {r.error}")
    return "\n".join(lines), (1 if apply and failed else 0)


def restore(bucket, workers: int = 8) -> tuple[str, int]:
    keys = [o.key for o in bucket.list(BACKUP_PREFIX)]
    failed: list[str] = []

    def one(k: str) -> None:
        try:
            bucket.copy(k, k[len(BACKUP_PREFIX) :])
        except Exception as e:  # noqa: BLE001
            failed.append(f"{k}: {type(e).__name__}: {e}")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, keys))
    out = [f"restored: {len(keys) - len(failed)} of {len(keys)}"] + [
        f"  FAILED {f}" for f in failed
    ]
    return "\n".join(out), (1 if failed else 0)


# ── cli ──────────────────────────────────────────────────────────────────


def _bucket_from_env(env_file: Optional[str]) -> S3Bucket:
    from dotenv import load_dotenv

    candidates = [Path(env_file)] if env_file else [ROOT / ".env"]
    if not env_file:
        # A git worktree has no .env: use the main checkout's.
        common = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--git-common-dir"],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if common:
            candidates.append((ROOT / common).resolve().parent / ".env")
    for c in candidates:
        if c.exists():
            load_dotenv(c, override=False)
            break
    from app.tts.remote_cache import R2AudioStore

    store = R2AudioStore.from_env()
    if store is None:
        sys.exit(
            "TTS_R2_* env missing (endpoint, key id, secret, bucket): no credentials"
        )
    return S3Bucket(store._client, store._bucket)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="default: counts only, no writes"
    )
    mode.add_argument("--apply", action="store_true", help="back up and overwrite")
    mode.add_argument("--restore", action="store_true", help="copy the backups back")
    ap.add_argument("--since", default=DEFAULT_SINCE)
    ap.add_argument("--until", default=DEFAULT_UNTIL)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--env-file")
    args = ap.parse_args(argv)

    bucket = _bucket_from_env(args.env_file)
    if args.restore:
        text, code = restore(bucket, args.workers)
    else:
        report = run(
            bucket,
            parse_time(args.since),
            parse_time(args.until),
            apply=args.apply,
            workers=args.workers,
        )
        text, code = summarize(report, args.apply)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
