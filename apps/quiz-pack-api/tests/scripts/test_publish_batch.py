"""`publish_batch.py` builds a payload the ratings API actually accepts (#154).

Two things could silently break the round rather than the script: the CLI
could stop reusing `build_page`'s blinding (two rounds blinded differently are
not comparable), or it could hand the API a question shape carrying arm/
provenance keys. Both are asserted against the REAL request model, so the test
fails the moment either contract moves.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from app.api.v1.ratings_schemas import CreateBatchRequest
from scripts.rating_page import build_page, export_ratings, links, publish_batch

ARM_A = [
    {
        "id": "orig-a1",
        "question": "Which planet has the shortest day?",
        "correct_answer": "Jupiter",
        "topic": "science",
        "difficulty": "medium",
        "source_url": "https://example.com/a1",
    },
    {
        "id": "orig-a2",
        "question": "What colour is a polar bear's skin?",
        "correct_answer": "b",
        "possible_answers": {"a": "White", "b": "Black"},
        "topic": "nature",
        "source_url": "https://example.com/a2",
    },
]
ARM_B = [
    {
        "id": "orig-b1",
        "question": "Which sea has no coastline?",
        "correct_answer": "The Sargasso Sea",
        "topic": "geography",
        "source_url": "https://example.com/b1",
    },
]


@pytest.fixture
def arm_files(tmp_path: Path) -> list[str]:
    specs = []
    for name, rows in (("alpha", ARM_A), ("beta", ARM_B)):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(rows), encoding="utf-8")
        specs.append(f"{name}={path}")
    return specs


def test_uses_build_pages_own_blinding(arm_files: list[str]) -> None:
    """Imported, not reimplemented — a copy would drift between the two modes."""
    assert publish_batch.select_and_blind is build_page.select_and_blind

    questions, mapping = build_page.select_and_blind(arm_files, seed=154, dedupe=False)
    assert [q["id"] for q in questions] == ["q01", "q02", "q03"]
    assert {m["arm"] for m in mapping.values()} == {"alpha", "beta"}


def test_payload_is_accepted_and_carries_no_arm(arm_files: list[str]) -> None:
    questions, mapping = build_page.select_and_blind(arm_files, seed=154, dedupe=False)
    payload = {
        "title": "Kolo 3",
        "questions": [publish_batch.to_api_question(q) for q in questions],
        "mapping": mapping,
    }

    parsed = CreateBatchRequest.model_validate(payload)
    assert len(parsed.questions) == 3

    # Whatever the arms were called, none of it may sit in the rater payload.
    visible = json.dumps([q.model_dump() for q in parsed.questions])
    for leak in ("alpha", "beta", "orig-a1", "orig-b1"):
        assert leak not in visible
    # …while the server-side mapping still unblinds every question.
    assert set(mapping) == {q.qid for q in parsed.questions}


def test_meta_carries_the_card_fields(arm_files: list[str]) -> None:
    """The page renders options/topic/source from `meta`; dropping them would
    quietly turn an MCQ card into a bare question."""
    questions, _ = build_page.select_and_blind(arm_files, seed=154, dedupe=False)
    mcq = next(
        publish_batch.to_api_question(q)
        for q in questions
        if q["question"].startswith("What colour")
    )
    assert mcq["answer"] == "b"
    assert mcq["meta"]["options"] == {"a": "White", "b": "Black"}
    assert mcq["meta"]["topic"] == "nature"
    assert mcq["meta"]["source_url"] == "https://example.com/a2"


def test_dedupe_by_fact_flag_reaches_the_selection(tmp_path: Path) -> None:
    """Two arms building on the same source must collapse to one card."""
    same_fact = [{"id": "x", "question": "Q", "correct_answer": "a",
                  "source_url": "https://example.com/shared"}]
    specs = []
    for name in ("alpha", "beta"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(same_fact), encoding="utf-8")
        specs.append(f"{name}={path}")

    kept, mapping = build_page.select_and_blind(specs, seed=1, dedupe=True)
    assert len(kept) == 1 and len(mapping) == 1


CREATED = {
    "batch_id": "11111111-1111-4111-8111-111111111111",
    "link_token": "secret-link-token",
    "link_expires_at": "2027-01-08T00:00:00Z",
}


def test_link_goes_to_a_private_file_not_to_the_output(
    arm_files: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Run output is teed into logs that get committed (#266)."""
    monkeypatch.setattr(links, "LINKS_DIR", tmp_path / "links")
    monkeypatch.setattr(
        publish_batch.httpx, "post", lambda *a, **k: httpx.Response(201, json=CREATED)
    )
    monkeypatch.setattr(
        "sys.argv",
        ["publish_batch.py", "--arm", arm_files[0], "--seed", "1", "--admin-key", "k",
         "--base-url", "https://pack.example", "--rater", "michal"],
    )
    publish_batch.main()

    out = capsys.readouterr().out
    assert CREATED["link_token"] not in out
    saved = tmp_path / "links" / f"{CREATED['batch_id']}.txt"
    assert str(saved) in out
    assert saved.read_text() == (
        "https://pack.example/web/rate/secret-link-token?rater=michal\n"
    )
    assert saved.stat().st_mode & 0o077 == 0


def test_default_links_folder_is_gitignored() -> None:
    probe = links.LINKS_DIR / "x.txt"
    assert (
        subprocess.run(
            ["git", "check-ignore", "-q", str(probe)], cwd=Path(__file__).parent
        ).returncode
        == 0
    )


def test_export_closes_the_round_first_or_says_it_stays_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Closing after the download would lose a rating saved in between, and
    forgetting to decide would leave the round open."""
    calls: list[str] = []

    def _post(url: str, **_: object) -> httpx.Response:
        calls.append(url)
        return httpx.Response(200, json={})

    @contextmanager
    def _stream(_method: str, url: str, **_: object) -> Iterator[httpx.Response]:
        calls.append(url)
        yield httpx.Response(200, text='{"score": 1}\n')

    monkeypatch.setattr(export_ratings.httpx, "post", _post)
    monkeypatch.setattr(export_ratings.httpx, "stream", _stream)
    argv = ["export_ratings.py", "--base-url", "http://x", "--admin-key", "k",
            "--out", str(tmp_path / "r.jsonl")]

    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit):
        export_ratings.main()
    assert calls == []

    monkeypatch.setattr("sys.argv", [*argv, "--close-batch", "b1"])
    export_ratings.main()
    assert calls == [
        "http://x/v1/ratings/batches/b1/close",
        "http://x/v1/ratings/export",
    ]
