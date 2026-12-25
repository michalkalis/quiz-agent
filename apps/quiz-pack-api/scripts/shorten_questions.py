#!/usr/bin/env python3
"""Shorten existing questions under the plain-stem rule (#261 — plain, direct questions).

Every adult question text that breaks the rule (one sentence <= 18 words, or a
short context + the question, two sentences <= 22 words) is rewritten, longest
first (texts held by `hold_overlong_questions.py` first), checked, and only then
written back through the #238 gates. Core: `app.corpus.shorten`,
`shorten_llm`, `shorten_apply`. A work list (JSON, one state per text) carries
the run, so every mode is resumable and idempotent.

  plan     read-only SELECT: the texts breaking the rule -> work list
  rewrite  model rewrite + deterministic post-checks + independent verification
           (Claude subscription only, `session:opus`); `cannot_shorten` stays
           for a person
  apply    `--dry-run` (default) / `--execute`: gates-v2 on the new text, write
           only a pass (see `shorten_apply`)
  report   counts, word stats, before/after pairs as Markdown

Usage (from apps/quiz-pack-api/, prod through the SSH tunnel):

    python scripts/shorten_questions.py plan --database-url URL --out W.json \\
        [--languages en,sk] [--kinds question] [--held-only] [--quota en=40,sk=20]
    python scripts/shorten_questions.py rewrite --worklist W.json [--limit 100] \\
        [--languages sk,cs] [--retry-failed] [--redo-verified]
    python scripts/shorten_questions.py apply --worklist W.json --database-url URL \\
        --factcheck subscription --paid-sample 0.1 --applied-by NAME --execute [--limit 50]
    python scripts/shorten_questions.py report --worklist W.json --md pairs.md

Search vectors: apply embeds each written text again (`embedding`, `embedding_qa`;
text-embedding-3-small, needs OPENAI_API_KEY, well under a cent per 1000 texts).

Extension point (not built): an English text that is shortened stales its
stored sk/cs translations (trigger); a later step re-translates them from the
new English text and gates them in the same pass (`AFTER_PARENT` items mark
the held translations waiting for that).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import statistics
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.image_generation.env_loader import load_env

load_env()

from app.corpus import shorten as sh
from app.corpus import shorten_apply as sa
from app.corpus.overlong_hold import word_count
from app.corpus.shorten_llm import DEFAULT_MODEL, Shortener
from scripts.import_questions_json import (
    _gate_options,
    add_factcheck_args,
    check_factcheck_args,
)


def load_worklist(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_worklist(path: Path, data: dict) -> None:
    """Atomic: a crash mid-write never loses the states already reached."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _quota(raw: str | None) -> dict[str, int] | None:
    if not raw:
        return None
    return {k: int(v) for k, v in (p.split("=") for p in raw.split(","))}


def _engine(url: str):
    from app.db.engine import build_engine

    return build_engine(url)


async def cmd_plan(args: argparse.Namespace) -> int:
    engine = _engine(args.database_url)
    try:
        async with engine.connect() as conn:
            await conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            items = await sh.plan_texts(
                conn, languages=args.languages.split(",") if args.languages else None,
                kinds=args.kinds.split(","), held_only=args.held_only)
            await conn.rollback()
    finally:
        await engine.dispose()
    items = sh.order_and_pick(items, _quota(args.quota))
    out = Path(args.out)
    if out.exists():  # idempotent: keep the states of texts already in the list
        known = {i["key"]: i for i in load_worklist(out)["items"]}
        items = [known.get(i["key"], i) for i in items]
    meta = {"planned_at": datetime.now(UTC).isoformat(), "prompt_version": sh.PROMPT_VERSION,
            "args": {k: v for k, v in vars(args).items() if k not in ("database_url", "func")}}
    save_worklist(out, {"meta": meta, "items": items})
    by = Counter((i["kind"], i["lang"], i["state"]) for i in items)
    for key, n in sorted(by.items()):
        print(f"  {n:>5}  {' '.join(key)}")
    print(f"{len(items)} text(s) -> {out}")
    return 0


async def cmd_rewrite(args: argparse.Namespace) -> int:
    from quiz_shared.llm.session_cli import ensure_subscription_login

    if args.model.startswith("session:"):
        ensure_subscription_login()  # fail loud instead of billing an API
    path = Path(args.worklist)
    data = load_worklist(path)
    langs = args.languages.split(",") if args.languages else None
    todo = [i for i in data["items"] if (langs is None or i["lang"] in langs)
            and sh.wants_rewrite(i, args.retry_failed, args.redo_verified)][: args.limit]
    batches = [todo[s : s + args.batch_size] for s in range(0, len(todo), args.batch_size)]
    shortener = Shortener(args.model)
    sem, lock = asyncio.Semaphore(args.concurrency), asyncio.Lock()
    print(f"rewriting {len(todo)} text(s) in {len(batches)} batch(es) with {args.model}")

    async def one(batch: list[dict]) -> None:
        async with sem:
            await shortener.rewrite_batch(batch)
        async with lock:
            usage = data["meta"].setdefault("usage", {})
            for k, v in shortener.usage.items():
                usage[k] = usage.get(k, 0) + v
            shortener.usage = dict.fromkeys(shortener.usage, 0)
            save_worklist(path, data)
            print("  " + " ".join(f"{s}={n}" for s, n in Counter(i["state"] for i in batch).items()))

    await asyncio.gather(*(one(b) for b in batches))
    print(json.dumps(Counter(i["state"] for i in data["items"]), indent=1))
    return 0


async def cmd_apply(args: argparse.Namespace) -> int:
    if args.execute and not (args.applied_by or "").strip():
        print("--execute needs --applied-by")
        return 2
    path = Path(args.worklist)
    data = load_worklist(path)
    langs = args.languages.split(",") if args.languages else None
    todo = [i for i in sa.select_for_apply(data["items"])
            if langs is None or i["lang"] in langs][: args.limit]
    questions = [i for i in todo if i["kind"] == "question"]
    embed = None
    if args.execute and questions:
        if not os.getenv("OPENAI_API_KEY"):  # fail loud before any text is written
            print("OPENAI_API_KEY not set: the new texts need new search vectors")
            return 2
        embed = sa.openai_embedder()
    engine = _engine(args.database_url)
    try:
        stats = await sa.apply_questions(
            engine, questions, actor=args.applied_by or "",
            execute=args.execute, gate_options=_gate_options(args), embed=embed,
            on_chunk=lambda: save_worklist(path, data))
        await sa.apply_translations(
            engine, [i for i in todo if i["kind"] == "translation"],
            actor=args.applied_by or "", execute=args.execute)
    finally:
        save_worklist(path, data)
        await engine.dispose()
    print(json.dumps(Counter(i.get("apply") for i in todo), indent=1))
    print(f"gates: {stats}")
    if stats.get("budget_reached"):
        if args.factcheck == "subscription":
            print(f"MONTHLY PAID FACT-CHECK CAP REACHED: {stats['budget_reached']} paid spot "
                  "check(s) skipped; those texts were decided by the subscription (Opus) "
                  "verdict alone")
        else:
            print(f"MONTHLY PAID FACT-CHECK CAP REACHED: {stats['budget_reached']} text(s) "
                  "left unchecked (held); re-run next month or use --factcheck subscription")
    if not args.execute:
        print("Dry run: no gate call, no write. Re-run with --execute.")
    return 0


def report_markdown(items: list[dict]) -> str:
    states = Counter(i["state"] for i in items)
    ok = [i for i in items if i["state"] == sh.VERIFIED]
    lines = ["# Shortening pairs", "", "| state | texts |", "|---|---|"]
    lines += [f"| {s} | {n} |" for s, n in states.most_common()]
    if ok:
        before = [i["words"] for i in ok]
        after = [word_count(i["rewrite"]["question"]) for i in ok]
        context = sum(1 for i in ok if i["rewrite"].get("form") == "context")
        stats = (f"Verified: words median {statistics.median(before)} -> "
                 f"{statistics.median(after)}, max {max(before)} -> {max(after)}, "
                 f"context form {context}")
        lines += ["", stats]
    for i in items:
        lines += ["", f"## {i['lang']} {i['kind']} {i['id'][:8]} — {i['state']} ({i['words']} words)",
                  f"- before: {i['question']}", f"- answer: {i.get('correct_answer')}"]
        if i.get("rewrite"):
            lines.append(f"- after: {i['rewrite']['question']}")
            if i["rewrite"]["explanation"] != (i.get("explanation") or "").strip():
                lines.append(f"- explanation now: {i['rewrite']['explanation']}")
        if i.get("reason"):
            lines.append(f"- reason: {i['reason']}")
    return "\n".join(lines) + "\n"


def cmd_report(args: argparse.Namespace) -> int:
    data = load_worklist(Path(args.worklist))
    md = report_markdown(data["items"])
    if args.md:
        Path(args.md).write_text(md, encoding="utf-8")
    print(md.split("\n## ")[0])
    print(f"usage: {data['meta'].get('usage')}")
    return 0


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan")
    s.add_argument("--database-url", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--languages", help="Comma list, e.g. en,sk,cs,uk (default all).")
    s.add_argument("--kinds", default="question,translation")
    s.add_argument("--held-only", action="store_true", help="Only texts under overlong_hold.")
    s.add_argument("--quota", help="Max texts per language, e.g. en=40,sk=20,cs=10.")
    s = sub.add_parser("rewrite")
    s.add_argument("--worklist", required=True)
    s.add_argument("--limit", type=int, default=None, help="At most this many texts this run.")
    s.add_argument("--batch-size", type=int, default=8)
    s.add_argument("--concurrency", type=int, default=2)
    s.add_argument("--model", default=DEFAULT_MODEL)
    s.add_argument("--retry-failed", action="store_true",
                   help="Also retry post-check/verification failures once, with the reason.")
    s.add_argument("--redo-verified", action="store_true",
                   help="Rewrite again verified texts not written yet, and texts the sk/cs "
                        "language gate held (with its findings), e.g. after a prompt fix.")
    s.add_argument("--languages", help="Comma list: only these languages this run.")
    ap = sub.add_parser("apply")
    ap.add_argument("--worklist", required=True)
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--limit", type=int, default=None, help="At most this many texts this run.")
    ap.add_argument("--applied-by")
    ap.add_argument("--languages", help="Comma list: only these languages this run.")
    add_factcheck_args(ap)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Default: no gate call, no write.")
    mode.add_argument("--execute", action="store_true")
    s = sub.add_parser("report")
    s.add_argument("--worklist", required=True)
    s.add_argument("--md")
    args = p.parse_args()
    if args.cmd == "apply":
        check_factcheck_args(ap, args)
    if args.cmd == "report":
        return cmd_report(args)
    return asyncio.run({"plan": cmd_plan, "rewrite": cmd_rewrite, "apply": cmd_apply}[args.cmd](args))


if __name__ == "__main__":
    sys.exit(main())
