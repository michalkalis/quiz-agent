"""Importer gates on `scripts/import_questions_json.py`: #158 guard + #177 auto.

The gen-review 2026-08-09 part-4 verdict: an unverified/held question never
enters the corpus. The importer used to stamp EVERY row with the requested
`--review-status` (then defaulting to `approved`) without ever reading
`generation_metadata.extra` — so a question the verifier held (or explicitly
failed) could be batch-imported straight into the served corpus. These tests
pin the guard: held/failed rows are rejected loudly, clean and hand-curated
rows still import.

The second half pins #177 (founder 2026-09-10): review status is now decided
per row, so a clean EN row with a source becomes a gates-v2 candidate (#238
F6: only the gates, run on --execute, can approve it) while anything short of
that stays `pending_review`. The #158 guard runs
FIRST — "held" still means "does not enter", whatever the approval predicate
would say.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import scripts.import_questions_json as importer
from app.corpus.importer import GATES_NOT_RUN
from scripts.import_questions_json import AUTO_REVIEW_STATUS, _load_questions


def _row(qid: str, extra: dict | None = None) -> dict:
    row: dict = {
        "id": qid,
        "question": f"stub question {qid}",
        "correct_answer": "answer",
        "topic": "General",
        "category": "general",
        "difficulty": "medium",
    }
    if extra is not None:
        row["generation_metadata"] = {"extra": extra}
    return row


def _write(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(rows))
    return path


def test_held_for_review_row_is_rejected(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        [
            _row("q_clean", {"verified": True, "verification_score": 0.9}),
            _row("q_held", {"verified": False, "held_for_review": True}),
        ],
    )
    loaded = _load_questions([path], "approved")
    assert {q.id for q in loaded} == {"q_clean"}


def test_verification_failed_row_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, [_row("q_failed", {"verified": False})])
    assert _load_questions([path], "approved") == []


def test_rejection_is_independent_of_review_status(tmp_path: Path) -> None:
    # Even importing as pending_review must not smuggle a held row in — the
    # corpus has no review queue; "held" means "does not enter", full stop.
    path = _write(tmp_path, [_row("q_held", {"held_for_review": True})])
    assert _load_questions([path], "pending_review") == []


def test_hand_curated_row_without_pipeline_provenance_imports(tmp_path: Path) -> None:
    # No generation_metadata at all (hand-written corpus content that never
    # ran the pipeline) — the guard targets pipeline provenance only.
    path = _write(tmp_path, [_row("q_manual")])
    loaded = _load_questions([path], "approved")
    assert [q.id for q in loaded] == ["q_manual"]


def test_cli_default_review_status_is_auto(monkeypatch, tmp_path: Path) -> None:
    """#177 (founder 2026-09-10): the default is the per-row decision, not one
    status for the batch. A batch imported without an explicit verdict must NOT
    be force-stamped — every row is judged on its own gate evidence.
    """
    path = _write(tmp_path, [_row("q_clean", {"verified": True})])
    captured: dict[str, str] = {}

    async def _fake_run(args) -> int:
        captured["review_status"] = args.review_status
        return 0

    monkeypatch.setattr(importer, "_run", _fake_run)
    monkeypatch.setattr(
        sys, "argv", ["import_questions_json.py", "--json-path", str(path)]
    )

    assert importer.main() == 0
    assert captured["review_status"] == AUTO_REVIEW_STATUS


# --- #177 per-row machine approval -------------------------------------------
#
# Why these scenarios: `approved` is served to every client, App Store
# included. Auto mode is the only path that can produce it without a human, so
# each test below pins one half of the rule — a clean EN row earns it AND
# carries a machine marker, and a row with any finding (or missing evidence)
# does not.


def _clean_row(qid: str = "q_auto", **overrides) -> dict:
    row = _row(
        qid,
        {"verified": True, "verification_score": 0.9, "factcheck_tier": "web"},
    )
    row["question"] = "Which planet in our solar system spins fastest on its axis?"
    row["correct_answer"] = "Jupiter"
    row["language"] = "en"
    row["source_url"] = "https://en.wikipedia.org/wiki/Jupiter"
    row.update(overrides)
    return row


def test_clean_english_row_is_only_a_candidate_before_gates_v2(tmp_path: Path) -> None:
    """#238 F6 (importer path to approved): a row the #177 predicate finds clean
    still never reached a fact-check of its explanation or its source, so the
    parse/prepare step alone must not approve it. It waits, marked as a
    gates-v2 candidate, and carries no machine marker yet."""
    path = _write(tmp_path, [_clean_row()])
    stats: dict = {}

    loaded = _load_questions([path], AUTO_REVIEW_STATUS, stats)

    assert [q.review_status for q in loaded] == ["pending_review"]
    assert stats["pending_reasons"] == {"q_auto": GATES_NOT_RUN}
    assert loaded[0].reviewed_by is None and loaded[0].reviewed_at is None


def test_auto_mode_keeps_a_row_without_a_source_pending(tmp_path: Path) -> None:
    """Source mandatory (founder 2026-09-09): no `source_url`, no approval —
    and no machine marker either, so a human verdict is still pending."""
    path = _write(tmp_path, [_clean_row(source_url=None)])

    loaded = _load_questions([path], AUTO_REVIEW_STATUS)

    assert [q.review_status for q in loaded] == ["pending_review"]
    assert loaded[0].reviewed_by is None


def test_auto_mode_keeps_a_flagged_row_pending(tmp_path: Path) -> None:
    """A persisted shadow finding (#177 T1) is the whole signal the rule turns
    on: flagged-but-kept rows stay TestFlight-only."""
    flagged = _clean_row()
    flagged["generation_metadata"]["extra"]["craft_flag"] = "stem_leak(jupiter)"
    path = _write(tmp_path, [flagged])

    loaded = _load_questions([path], AUTO_REVIEW_STATUS)

    assert [q.review_status for q in loaded] == ["pending_review"]


def test_explicit_status_still_forces_every_row(tmp_path: Path) -> None:
    """The quarantine path must stay absolute: `--review-status pending_review`
    quarantines even a row the machine would have approved."""
    path = _write(tmp_path, [_clean_row()])

    forced = _load_questions([path], "pending_review")

    assert [q.review_status for q in forced] == ["pending_review"]
    assert forced[0].reviewed_by is None


def test_forced_approved_is_a_gated_request_not_a_stamp(tmp_path: Path) -> None:
    """#238 F6: `--review-status approved` used to approve every row unread
    (prod: pyramids with an unrelated source, Star Wars, Styles). It is now
    accepted for old run scripts but only asks for approval: the row stays
    pending until gates-v2 passes, and the founder's rating is kept as the
    request, not as `reviewed_by` on an unchecked row."""
    row = _row("q_founder")  # hand-curated: no pipeline record at all
    row.update(
        language="sk",
        source_url="https://sk.wikipedia.org/wiki/Slon",
        reviewed_by="michal",
    )
    stats: dict = {}

    (q,) = _load_questions([_write(tmp_path, [row])], "approved", stats)

    assert q.review_status == "pending_review"
    assert q.reviewed_by is None
    assert q.generation_metadata.extra["approval_request"]["requested_by"] == "michal"
    # No pipeline fact-check record is required of a human request, but
    # everything else (source, gates-v2) still is.
    assert stats["pending_reasons"] == {"q_founder": GATES_NOT_RUN}


def test_forced_approved_without_source_stays_pending(tmp_path: Path) -> None:
    """A rating cannot replace the source rule (founder 2026-09-09)."""
    row = _row("q_nosrc")
    row.update(language="en", reviewed_by="michal")
    stats: dict = {}

    (q,) = _load_questions([_write(tmp_path, [row])], "approved", stats)

    assert q.review_status == "pending_review"
    assert stats["pending_reasons"] == {"q_nosrc": "no_source_url"}
