#!/usr/bin/env python3
"""JSON question batch → Postgres ``questions`` importer (#72 corpus swap).

Reads one or more JSON files each holding a list of Pydantic ``Question``
dicts (the persist-free harness output, e.g. ``data/generation-2026-07-10/
batch.json``), stamps the requested review_status, embeds rows that lack a
vector (OpenAI ``text-embedding-3-small``, batched), and inserts idempotently
on the primary key. Same seam and runbook shape as
``migrate_pending_to_postgres.py``.

Review status is decided **per row** by default (``--review-status auto``,
#177): a shared-corpus row (see
``app.scoring.machine_approval.MACHINE_APPROVABLE_LANGUAGES``) that clears the
machine predicate is a candidate, and with ``--execute`` it lands as
``approved`` (``reviewed_by="machine:gates-v2"``) only if it also passes
gates-v2 (#238 F6: source quality, sk/cs language gate, whole-question
fact-check within the monthly budget, ``app.corpus.qa_gates``). Anything else
lands as ``pending_review`` (TestFlight-only serving) with its reason.

``--review-status approved`` is accepted for old run scripts but no longer
forces anything: it is a human approval *request* that goes through the same
gates (only the pipeline's own fact-check record is not required). The
founder's rating stays on the row; it never sets ``approved`` by itself. Other
explicit statuses (``pending_review``, ``rejected``, ...) still force every row
(the quarantine path). A dry run never runs the gates, so it approves nothing.

The core (guard, status decision, embedding, insert) lives in
``app.corpus.importer`` (#202); this file is the CLI wrapper.

Usage
-----
::

    # Local dry-run (uses DATABASE_URL from .env), per-row auto status
    python scripts/import_questions_json.py --json-path data/generation-2026-07-10/batch.json

    # Prod execute (SSH tunnel: ssh -N -L 15432:127.0.0.1:5432 trubbo-prod)
    python scripts/import_questions_json.py \\
        --json-path data/generation-2026-07-10/batch.json \\
        --database-url "$PROD_DATABASE_URL" --execute

    # Stock import approved by Opus on the Claude subscription, gpt-5-mini
    # spot-checks 10 % of the passes (founder 2026-12-09, #238)
    python scripts/import_questions_json.py --json-path batch.json \\
        --factcheck subscription --paid-sample 0.1 --execute
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.image_generation.env_loader import load_env  # noqa: E402

load_env()

from app.corpus.importer import (  # noqa: E402
    APPROVAL_REQUEST_STATUS,
    AUTO_REVIEW_STATUS,
    GATES_NOT_RUN,
    EmbeddingKeyMissing,
    ImportResult,
    import_questions,
    parse_question_files,
    prepare_questions,
)
from app.db.models.question import REVIEW_STATUSES  # noqa: E402
from app.scoring.machine_approval import GATE_VERSION  # noqa: E402
from quiz_shared.llm.session_cli import ensure_subscription_login
from quiz_shared.models.question import Question  # noqa: E402

logger = logging.getLogger("import_questions_json")

SUBSCRIPTION = "subscription"
DEFAULT_PAID_SAMPLE = 0.1


def _load_questions(
    paths: List[Path], review_status: str, stats: dict | None = None
) -> List[Question]:
    """Parse the batches, drop #158-blocked rows, stamp the review status."""
    return prepare_questions(
        parse_question_files(paths, review_status), review_status, stats
    )


def _print_plan(result: ImportResult, args: argparse.Namespace) -> None:
    if result.skipped:
        print(f"REJECTED unverified/held rows: {len(result.skipped)} (see log above)")
    batches = (result.needs_embedding + args.batch_size - 1) // args.batch_size
    print(f"Unique across files:       {result.unique}")
    print(f"Already present in PG:     {result.already_present}")
    print(f"Would insert:              {result.to_insert} "
          f"(review_status={args.review_status!r})")
    if args.review_status in (AUTO_REVIEW_STATUS, APPROVAL_REQUEST_STATUS):
        # Only the gated modes produce a split (and machine markers) — printing
        # it for a forced status would claim `reviewed_by=machine:…` on
        # rows that will be inserted with NULL.
        _print_review_status_split(result)
    print(f"Need embedding:            {result.needs_embedding} "
          f"({batches} OpenAI batch call(s) of {args.batch_size}, "
          f"question + question/answer text per row)")


async def _run(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.json_path]
    missing = [p for p in paths if not p.exists()]
    if missing:
        logger.error("JSON file(s) not found: %s", ", ".join(str(p) for p in missing))
        return 1

    questions = parse_question_files(paths, args.review_status)
    execute = not (args.dry_run or not args.execute)
    try:
        result = await import_questions(
            questions,
            database_url_or_engine=args.database_url or None,
            review_status=args.review_status,
            execute=execute,
            batch_size=args.batch_size,
            on_plan=lambda r: _print_plan(r, args),
            gate_options=_gate_options(args),
        )
    except EmbeddingKeyMissing as exc:
        logger.error("%s", exc)
        return 2
    if execute:
        if result.gates_checked:
            print(f"gates-v2 checked:          {result.gates_checked} candidate(s), "
                  f"approved {result.approved}, fact-check spend "
                  f"${result.factcheck_cost_cents / 100:.2f}")
            _print_review_status_split(result)
            repairs = result.explanation_repairs
            if repairs.get("tried"):
                print(f"explanation repair:        tried {repairs['tried']}, "
                      f"repaired and approved {repairs['repaired']}")
        if args.factcheck == SUBSCRIPTION and result.gates_checked:
            s = result.spot_checks
            print(f"subscription fact-check:   checked {result.gates_checked}, approved "
                  f"{result.approved}; spot checks run {s['run']} / agreed "
                  f"{s['agreed']} / disagreed {s['disagreed']} / skipped "
                  f"{s['skipped']}; paid spend ${result.factcheck_cost_cents / 100:.2f}")
        elif result.budget_reached:
            print(f"MONTHLY FACT-CHECK BUDGET REACHED: {result.budget_reached} "
                  "candidate(s) left pending_review unchecked")
        print(f"Inserted: {result.inserted}")
    return 0


def _gate_options(args: argparse.Namespace) -> dict | None:
    if args.factcheck != SUBSCRIPTION:
        return None
    return {"subscription_factcheck": True, "paid_sample": args.paid_sample}


def add_factcheck_args(parser: argparse.ArgumentParser) -> None:
    """``--factcheck`` / ``--paid-sample``; shared with ``regate_unchecked_pending``."""
    parser.add_argument("--factcheck", default="paid", choices=("paid", SUBSCRIPTION),
                        help="Who approves gates-v2 candidates. 'paid' (default): "
                             "gpt-5-mini + web inside the monthly cap. 'subscription' "
                             "(stock imports, founder 2026-12-09): Opus on the Claude "
                             "subscription approves, gpt-5-mini spot-checks a sample.")
    parser.add_argument("--paid-sample", type=float,
                        help="Share of Opus passes also checked by gpt-5-mini, 0..1 "
                             f"(default {DEFAULT_PAID_SAMPLE}; only with "
                             "--factcheck subscription).")


def check_factcheck_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Validate the fact-check choice; exits through ``parser.error``."""
    if args.factcheck == SUBSCRIPTION:
        if args.paid_sample is None:
            args.paid_sample = DEFAULT_PAID_SAMPLE
        if not 0.0 <= args.paid_sample <= 1.0:
            parser.error("--paid-sample must be between 0 and 1")
        try:  # Opus must run on the subscription, never on billed API auth
            ensure_subscription_login()
        except RuntimeError as exc:
            parser.error(str(exc))
    elif args.paid_sample is not None:
        parser.error("--paid-sample needs --factcheck subscription")


def _print_review_status_split(result: ImportResult) -> None:
    """Show the approved/pending split and the top reasons rows stayed pending.

    A silent count would hide a systematic miss (e.g. a whole batch blocked on
    one missing field) behind "0 approved" — the reasons make it legible
    before `--execute`.
    """
    print(f"  machine-approved:        {result.approved} (reviewed_by={GATE_VERSION!r})")
    print(f"  pending_review:          {result.pending}")
    candidates = result.block_reasons.get(GATES_NOT_RUN, 0)
    if candidates:
        print(f"  gates-v2 candidates:     {candidates} (fact-check runs only with "
              "--execute, inside the monthly budget)")
    top = sorted(result.block_reasons.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    for reason, count in top:
        print(f"    {count:>5}  {reason}")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Import JSON question batches into Postgres `questions`.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--json-path", action="append", required=True,
                        help="Path to a JSON list of Question dicts. Repeatable.")
    parser.add_argument("--database-url",
                        help="Postgres URL. Defaults to app.config.Settings.")
    parser.add_argument("--review-status", default=AUTO_REVIEW_STATUS,
                        choices=(AUTO_REVIEW_STATUS, *REVIEW_STATUSES),
                        help="review_status for imported rows. Default 'auto' (#177): decided per "
                             "row; a clean row becomes 'approved' (reviewed_by=machine:gates-v2) "
                             "only after passing gates-v2 on --execute (#238), the rest "
                             "'pending_review'. 'approved' is a gated approval request, not a "
                             "stamp. Any other value forces every row.")
    parser.add_argument("--batch-size", type=int, default=100,
                        help="OpenAI embedding batch size (default 100).")
    add_factcheck_args(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="Print counts; perform no writes (default).")
    mode.add_argument("--execute", action="store_true", help="Perform inserts.")
    args = parser.parse_args()
    if not args.dry_run and not args.execute:
        args.dry_run = True
    check_factcheck_args(parser, args)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
