"""#238 — offline fact-check of already-approved questions on the Claude subscription.

ADDITIONAL to the paid gpt-5-mini gate (which stays as it is): questions that
were approved without a fact-check get checked here with `claude -p` (Opus) at
zero API cost. Same prompt, source fetch and verifier call as the production
gate (`whole_question_check.check_whole_question`); only the transport differs.

Resumable: ids already in --out are skipped; one JSON line is appended per
question as soon as it finishes. A failed/timed-out call is recorded as
`unchecked` with the reason and never stops the run. Ctrl-C safe.

Records the model's own verdict with the confidence bar disabled (bar=0): the
2026-12-07 eval found Opus under-confident, so confidence is stored for the
reader to judge instead of turning passes into holds.

    uv run --no-sync python scripts/factcheck_recheck_subscription.py \
        --input unchecked.jsonl --out results_opus.jsonl --limit 150
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROGRESS_EVERY = 25
MAX_CONCURRENCY = 3
PAID_KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def require_session_model(model: str) -> None:
    """This script must never spend money: only `session:` (subscription) ids."""
    if not model.startswith("session:"):
        raise SystemExit(f"refusing model {model!r}: only session:* (subscription) models are allowed")


def blank_paid_keys() -> None:
    for k in PAID_KEYS:
        os.environ[k] = ""
    os.environ["LLM_GATEWAY"] = "direct"


def done_ids(out: Path) -> set[str]:
    if not out.exists():
        return set()
    ids = set()
    for line in out.open():
        try:
            ids.add(json.loads(line)["id"])
        except (ValueError, KeyError):  # a torn last line from a kill: redo that id
            continue
    return ids


def read_input(path: Path, limit: int | None, skip: set[str]) -> list[dict]:
    """First `limit` not-yet-done questions, in file order (newest first)."""
    todo = []
    for line in path.open():
        if not line.strip():
            continue
        q = json.loads(line)
        if q["id"] not in skip:
            todo.append(q)
        if limit is not None and len(todo) >= limit:
            break
    return todo


def _record(q: dict, model: str, wall_s: float, **fields) -> dict:
    return {
        "id": q["id"], "language": q.get("language"), "category": q.get("category"),
        "verdict": "unchecked", "confidence": 0.0, "findings": [], "hold_reasons": [],
        "source_status": "", "replacement_source_url": None, "model": model,
        "wall_s": round(wall_s, 1), "checked_at": datetime.now(UTC).isoformat(),
        **fields,
    }


async def check_one(q: dict, verifier, model: str, fetch) -> dict:
    from app.verification import whole_question_check as wq

    t0 = time.monotonic()
    try:
        source = await fetch(q.get("source_url") or "")
        res = await wq.check_whole_question(q, source, verifier, bar=0.0)
    except Exception as e:  # noqa: BLE001 one bad question never stops the run
        return _record(q, model, time.monotonic() - t0,
                       hold_reasons=[f"error: {type(e).__name__}: {e}"[:300]])
    return _record(q, model, time.monotonic() - t0, verdict=res.verdict,
                   confidence=res.confidence, findings=res.findings,
                   hold_reasons=res.hold_reasons, source_status=res.source_status,
                   replacement_source_url=res.replacement_source_url)


def summary(recs: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in recs:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    mean = sum(r["wall_s"] for r in recs) / len(recs) if recs else 0.0
    return f"done {len(recs)}: {counts} mean wall {mean:.1f}s"


async def run(questions: list[dict], out: Path, verifier, model: str, concurrency: int,
              fetch=None) -> list[dict]:
    if fetch is None:
        from app.verification.source_fetch import fetch_source as fetch
    sem = asyncio.Semaphore(concurrency)
    recs: list[dict] = []

    async def one(q: dict) -> None:
        async with sem:
            rec = await check_one(q, verifier, model, fetch)
        with out.open("a") as f:  # no await between open and write: lines never interleave
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        recs.append(rec)
        if len(recs) % PROGRESS_EVERY == 0:
            print(f"[{len(recs)}/{len(questions)}] {summary(recs)}", flush=True)

    await asyncio.gather(*(one(q) for q in questions))
    return recs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--model", default="session:opus")
    a = ap.parse_args()
    require_session_model(a.model)
    if not 1 <= a.concurrency <= MAX_CONCURRENCY:
        raise SystemExit(f"--concurrency must be 1..{MAX_CONCURRENCY}")
    blank_paid_keys()
    out = Path(a.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    todo = read_input(Path(a.input), a.limit, done_ids(out))
    from app.verification.fact_verifier import FactVerifier

    verifier = FactVerifier(a.model)
    print(f"model={a.model} to check={len(todo)} (resume skips ids already in {out})", flush=True)
    t0 = time.monotonic()
    try:
        recs = asyncio.run(run(todo, out, verifier, a.model, a.concurrency))
    except KeyboardInterrupt:
        recs = [json.loads(ln) for ln in out.open()] if out.exists() else []
        print("interrupted; rerun the same command to resume", flush=True)
    print(summary(recs), f"total wall {time.monotonic() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
