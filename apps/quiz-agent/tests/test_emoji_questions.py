"""#269 — emoji puzzles: who gets one, what is seen and what is heard.

Why these matter:
- Founder 2026-12-30: puzzles come in the mixed quiz with voice on too, so the
  voice has to name the pictures; a driver must be able to answer unseen.
- A puzzle is wordplay in one language; in any other it has no answer.
- Installed apps load the picture straight from its URL, so a relative one
  would leave an empty card.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from PIL import Image
from quiz_shared.database.pgvector_client import _build_where
from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession

from app.api.routes import emoji, tts
from app.emoji import library
from app.retrieval.question_retriever import EMOJI_BLOCK, QuestionRetriever
from app.serializers import question_to_dict

PICTURE = "/api/v1/emoji/sk-02.png"  # mosquito, arrow, donkey


def _question(qid: str, puzzle: bool = True, media_url: str = PICTURE) -> Question:
    return Question(
        id=qid,
        question="Ktoré porekadlo je to?",
        type="image" if puzzle else "text",
        image_subtype="emoji" if puzzle else None,
        correct_answer="Robiť z komára somára",
        topic="Slovenčina",
        category="general",
        difficulty="easy",
        language="sk",
        media_url=media_url if puzzle else None,
        created_at=datetime.now(timezone.utc),
    )


class Store:
    def __init__(self, rows):
        self.rows = rows
        self.filters: list[dict] = []

    async def sample(self, filters, n_results, excluded_ids):
        self.filters.append(filters)
        return [q for q in self.rows if q.id not in excluded_ids]

    async def get(self, qid):
        return _question(qid, qid.startswith("emo"))


def _session(**kw) -> QuizSession:
    return QuizSession(
        session_id="s",
        current_difficulty="random",
        **{"language": "sk", "include_emoji": True, **kw},
    )


async def _play(session, rounds: int, seed: int, rows=None) -> list[str]:
    rows = rows or [_question(f"emo{i}") for i in range(9)]
    retriever = QuestionRetriever(question_store=Store(rows), rng=random.Random(seed))
    for i in range(rounds):
        puzzle = await retriever._emoji_question(session, session.asked_question_ids)
        session.asked_question_ids.append(puzzle.id if puzzle else f"txt{i}")
    return session.asked_question_ids


@pytest.mark.asyncio
async def test_one_puzzle_in_every_ten_and_never_first():
    for seed in range(60):
        asked = await _play(_session(), 30, seed)
        for start in range(0, 30, EMOJI_BLOCK):
            block = [q.startswith("emo") for q in asked[start : start + EMOJI_BLOCK]]
            assert sum(block) == 1 and not block[0], (seed, asked)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "limits",
    [
        {"include_emoji": False},
        {"preferred_categories": ["history"]},
        {"pack_id": "11111111-1111-1111-1111-111111111111"},
        {"age_band": "7-9"},
    ],
)
async def test_no_puzzle_outside_the_mixed_quiz_or_with_the_switch_off(limits):
    for seed in range(20):
        asked = await _play(_session(**limits), 20, seed)
        assert not any(q.startswith("emo") for q in asked)


@pytest.mark.asyncio
async def test_a_puzzle_without_our_picture_is_never_asked():
    lost = _question("emo1", media_url="/api/v1/emoji/sk-99.png")
    for seed in range(20):
        asked = await _play(_session(), 20, seed, rows=[lost])
        assert "emo1" not in asked


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["sk", "cs", "en"])
async def test_the_draw_keeps_the_language_and_the_review_gate(language):
    """App Store players get approved puzzles only, in their own language."""
    store = Store([_question("emo1")])
    retriever = QuestionRetriever(question_store=store, rng=random.Random(1))
    session = _session(
        language=language, asked_question_ids=[f"txt{i}" for i in range(9)]
    )
    await retriever._emoji_question(session, [])
    drawn = store.filters[0]
    assert drawn["language"] == language and "$or" not in drawn
    assert drawn["review_status"] == "approved" and drawn["pack_id"] is None
    assert (drawn["type"], drawn["image_subtype"]) == ("image", "emoji")


@pytest.mark.asyncio
async def test_a_player_with_pictures_on_gets_puzzles_only_from_their_own_draw():
    """A puzzle is stored as an image. Without its own exclusion the ordinary
    draw would serve it past the switch, the cap and the chosen categories,
    and the voice would not name the pictures."""
    session = _session(include_images=True)
    store = Store([_question("emo1")])
    retriever = QuestionRetriever(question_store=store, rng=random.Random(1))
    ordinary = retriever._build_metadata_filters("easy", session)
    assert "image" in ordinary["type"]["$in"]
    (kept,) = _build_where({"image_subtype": ordinary["image_subtype"]})
    sql = str(kept.compile(compile_kwargs={"literal_binds": True}))
    assert "NOT LIKE 'emoji'" in sql and "IS NULL" in sql  # maps still pass

    session.asked_question_ids = [f"txt{i}" for i in range(9)]
    assert (await retriever._emoji_question(session, [])).id == "emo1"
    assert store.filters[0]["image_subtype"] == "emoji"


@pytest.mark.asyncio
async def test_the_drawn_puzzle_is_what_the_player_gets():
    retriever = QuestionRetriever(question_store=MagicMock())
    retriever._emoji_question = AsyncMock(return_value=_question("emo1"))
    regular = _session(server_excluded_ids=["played-before"])
    retriever._structure_fix_pending = AsyncMock(return_value=[])
    assert (await retriever.get_next_question(regular)).id == "emo1"


@pytest.mark.asyncio
@pytest.mark.parametrize("switch", [True, False])
async def test_puzzles_follow_the_server_switch(monkeypatch, switch):
    from app.api.deps import CreateSessionRequest

    from . import test_session_include_images as create

    monkeypatch.setattr("app.rate_limit.limiter.enabled", False)
    monkeypatch.setattr(
        "app.api.routes.sessions.resolve_session_subject",
        AsyncMock(return_value=MagicMock(subject_id="anon")),
    )
    monkeypatch.setattr("app.app_switches.is_on", AsyncMock(return_value=switch))
    session = await create._create(create.SessionManager(), CreateSessionRequest())
    assert session.include_emoji is switch


# ── what the player sees ────────────────────────────────────────────────────


def test_the_app_gets_a_full_picture_address_and_no_spoken_words():
    payload = question_to_dict(_question("emo1"))
    assert payload["media_url"] == "https://api.trubbo.app" + PICTURE
    assert payload["question"] == "Ktoré porekadlo je to?"
    foreign = _question("img1", media_url="https://cdn.example.com/map.png")
    assert question_to_dict(foreign)["media_url"] == "https://cdn.example.com/map.png"


def test_every_puzzle_has_a_picture_and_words_to_say():
    on_disk = {p.name for p in library.PICTURES_DIR.iterdir()}
    assert on_disk == set(library.manifest())
    for name, entry in library.manifest().items():
        assert entry["emoji"] and entry["spoken"].endswith("."), name
        with Image.open(library.PICTURES_DIR / name) as picture:
            assert picture.width == 1000 and picture.mode == "RGBA", name


@pytest.mark.asyncio
async def test_the_picture_is_served_and_nothing_else():
    app = FastAPI()
    app.state.limiter = emoji.limiter
    app.include_router(emoji.router, prefix="/api/v1")
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://t"
    ) as client:
        ok = await client.get(PICTURE)
        assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
        for name in ("sk-99.png", "manifest.json", "..%2Fmanifest.json"):
            assert (await client.get(f"/api/v1/emoji/{name}")).status_code == 404


# ── what the player hears ───────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "puzzle, said",
    [
        (True, "Komár, šípka, somár. Ktoré porekadlo je to?"),
        (False, "Ktoré porekadlo je to?"),
    ],
)
async def test_the_voice_names_the_pictures_first(puzzle, said):
    session = _session(
        current_question_id="q", current_question_text="Ktoré porekadlo je to?"
    )
    retriever = MagicMock(get=AsyncMock(return_value=_question("q", puzzle)))
    service = MagicMock(synthesize_question=AsyncMock(return_value=b"voice"))
    await tts.question_audio_response(session, MagicMock(), service, retriever, None)
    assert service.synthesize_question.await_args.kwargs["question_text"] == said
    assert session.current_question_text == "Ktoré porekadlo je to?"
