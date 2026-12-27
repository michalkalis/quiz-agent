"""``--ids-file``: a small batch is translated without touching the shared queue.

The queue holds hundreds of unrelated rows. A filter that is ignored, or that an
empty file silently switches off, would translate and approve them all.
"""

from __future__ import annotations

import uuid

import pytest

from scripts import translate_corpus as cli

MINE, OTHER = str(uuid.uuid4()), str(uuid.uuid4())


@pytest.fixture
def queue(monkeypatch):
    async def rows(_engine, _statuses):
        return [{"id": OTHER}, {"id": MINE}]

    async def states(_engine, _language):
        return {}

    monkeypatch.setattr(cli.ws, "fetch_source_rows", rows)
    monkeypatch.setattr(cli.ws, "fetch_translation_states", states)


@pytest.mark.asyncio
async def test_only_listed_questions_are_work(queue, tmp_path, capsys):
    missing = str(uuid.uuid4())
    path = tmp_path / "ids.txt"
    path.write_text(f"{MINE.upper()}\n\n{missing}\n")

    work = await cli._work(None, "sk", ["pending_review"], cli._wanted_ids(path))

    assert [r["id"] for r in work] == [MINE]
    assert missing in capsys.readouterr().err  # a typo is reported, not swallowed


@pytest.mark.asyncio
async def test_without_the_file_the_whole_queue_is_work(queue):
    work = await cli._work(None, "sk", ["pending_review"], cli._wanted_ids(None))
    assert [r["id"] for r in work] == [OTHER, MINE]


def test_an_empty_file_stops_the_run(tmp_path):
    path = tmp_path / "ids.txt"
    path.write_text("\n")
    with pytest.raises(SystemExit):
        cli._wanted_ids(path)


@pytest.mark.asyncio
async def test_verify_gates_only_the_listed_questions(monkeypatch, tmp_path):
    seen = {}

    async def verify_rows(_engine, _language, **kwargs):
        seen.update(kwargs)
        return {}

    monkeypatch.setattr(cli.ver, "verify_rows", verify_rows)
    path = tmp_path / "ids.txt"
    path.write_text(MINE)
    args = cli._parse_args(
        [
            "verify",
            "--language",
            "sk",
            "--limit",
            "15",
            "--confirm",
            "--ids-file",
            str(path),
        ]
    )

    await cli.cmd_verify(args, None)

    assert seen["question_ids"] == [MINE]
