"""#267 — sound questions: who gets one, how it sounds, and whose sound it is.

Why these matter:
- A build that cannot play clips decodes the unknown type as text and would ask
  a question nobody can answer, so only a session that asked for sounds, with
  the server switch on, may ever get one.
- Founder 2026-12-26: only in the mixed quiz, at most one in ten.
- A clip without recorded rights must never reach a player.
"""

from __future__ import annotations

import io
import random
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydub import AudioSegment
from pydub.generators import Sine
from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession

from app.api.routes import sounds, tts
from app.retrieval.question_retriever import SOUND_BLOCK, QuestionRetriever
from app.serializers import question_to_dict
from app.sounds import library

CLIP = "/api/v1/sounds/clip-04.mp3"


def _question(qid: str, type: str = "audio", media_url: str | None = CLIP) -> Question:
    return Question(
        id=qid,
        question="Who is sawing in the jungle?",
        type=type,
        correct_answer="Jaguar",
        topic="Animals",
        category="nature",
        difficulty="easy",
        media_url=media_url if type == "audio" else None,
        created_at=datetime.now(timezone.utc),
    )


class Store:
    """Holds one sound question and records what the sound draw asked for."""

    def __init__(self, rows):
        self.rows = rows
        self.filters: list[dict] = []

    async def sample(self, filters, n_results, excluded_ids):
        self.filters.append(filters)
        return [q for q in self.rows if q.id not in excluded_ids]

    async def get(self, qid):
        return _question(qid, "audio" if qid.startswith("snd") else "text")


def _session(**kw) -> QuizSession:
    return QuizSession(
        session_id="s",
        language="en",
        current_difficulty="random",
        **{"include_sounds": True, **kw},
    )


async def _play(session, rounds: int, seed: int = 1, rows=None) -> list[str]:
    """Walk ``rounds`` questions the way the serve path does."""
    rows = rows or [_question(f"snd{i}") for i in range(9)]
    retriever = QuestionRetriever(question_store=Store(rows), rng=random.Random(seed))
    for i in range(rounds):
        sound = await retriever._sound_question(session, session.asked_question_ids)
        session.asked_question_ids.append(sound.id if sound else f"txt{i}")
    return session.asked_question_ids


@pytest.mark.asyncio
async def test_one_sound_in_every_ten_never_first_and_never_two_in_a_row():
    for seed in range(60):
        asked = await _play(_session(), 30, seed)
        for start in range(0, 30, SOUND_BLOCK):
            block = [q.startswith("snd") for q in asked[start : start + SOUND_BLOCK]]
            assert sum(block) == 1 and not block[0], (seed, asked)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "limits",
    [
        {"include_sounds": False},
        {"preferred_categories": ["history"]},
        {"pack_id": "11111111-1111-1111-1111-111111111111"},
        {"age_band": "7-9"},
    ],
)
async def test_no_sound_outside_the_mixed_quiz_or_without_opt_in(limits):
    for seed in range(20):
        asked = await _play(_session(**limits), 20, seed)
        assert not any(q.startswith("snd") for q in asked)


@pytest.mark.asyncio
async def test_a_clip_without_recorded_rights_is_never_asked_about():
    stranger = _question("snd1", media_url="https://cdn.example.com/hit-song.mp3")
    unknown = _question("snd2", media_url="/api/v1/sounds/clip-99.mp3")
    for seed in range(20):
        asked = await _play(_session(), 20, seed, rows=[stranger, unknown])
        assert not any(q.startswith("snd") for q in asked)


@pytest.mark.asyncio
async def test_the_sound_draw_keeps_the_review_gate():
    """App Store players get approved questions only, sounds included."""
    store = Store([_question("snd1")])
    retriever = QuestionRetriever(question_store=store, rng=random.Random(1))
    session = _session(asked_question_ids=[f"txt{i}" for i in range(9)])
    assert (await retriever._sound_question(session, [])).id == "snd1"
    assert store.filters[0]["review_status"] == "approved"
    assert store.filters[0]["pack_id"] is None
    assert store.filters[0]["type"] == "audio"


def test_the_ordinary_draw_never_admits_a_sound():
    """Even an opted-in session: the cap lives in the separate draw."""
    retriever = QuestionRetriever(question_store=MagicMock())
    filters = retriever._build_metadata_filters("easy", _session())
    assert "audio" not in filters["type"]["$in"]


@pytest.mark.asyncio
async def test_the_drawn_sound_is_what_the_player_gets():
    retriever = QuestionRetriever(question_store=MagicMock())
    retriever._sound_question = AsyncMock(return_value=_question("snd1"))
    regular = _session(server_excluded_ids=["played-before"])
    assert (await retriever.get_next_question(regular)).id == "snd1"


@pytest.mark.asyncio
@pytest.mark.parametrize("asked", [True, False])
@pytest.mark.parametrize("switch", [True, False])
async def test_sounds_need_both_the_app_and_the_switch(monkeypatch, asked, switch):
    from app.api.deps import CreateSessionRequest

    from . import test_session_include_images as create

    monkeypatch.setattr("app.rate_limit.limiter.enabled", False)
    monkeypatch.setattr(
        "app.api.routes.sessions.resolve_session_subject",
        AsyncMock(return_value=MagicMock(subject_id="anon")),
    )
    monkeypatch.setattr("app.app_switches.is_on", AsyncMock(return_value=switch))
    session = await create._create(
        create.SessionManager(), CreateSessionRequest(include_sounds=asked)
    )
    assert session.include_sounds is (asked and switch)


# ── the clips and their rights ──────────────────────────────────────────────


def test_every_clip_has_rights_and_every_right_has_a_clip():
    on_disk = {p.name for p in library.CLIPS_DIR.iterdir()}
    assert on_disk == set(library.manifest())
    for name, entry in library.manifest().items():
        assert entry["author"] and entry["license"] and entry["verified_on"], name
        if entry["license"] != library.OWN_WORK:
            assert entry["source_page"] and entry["license_url"], name


def test_clips_stay_short():
    """A player waits through the clip on every play; 12 s is the ceiling."""
    for path in library.CLIPS_DIR.iterdir():
        assert AudioSegment.from_file(path).duration_seconds <= 12, path.name


def test_credit_goes_with_a_borrowed_sound_and_not_with_our_own():
    credit = question_to_dict(_question("snd1"))["media_credit"]
    assert credit["author"] == "About Zoos" and credit["license"] == "CC BY 4.0"
    assert credit["license_url"].startswith("https://creativecommons.org/")
    own = _question("snd2", media_url="/api/v1/sounds/clip-15.mp3")
    assert "media_credit" not in question_to_dict(own)


# ── what the player hears ───────────────────────────────────────────────────


def _speech() -> bytes:
    out = io.BytesIO()
    Sine(200).to_audio_segment(duration=1000).export(out, format="mp3")
    return out.getvalue()


@pytest.mark.asyncio
async def test_the_clip_follows_the_voice_in_one_recording():
    joined = AudioSegment.from_file(
        io.BytesIO(await library.speech_with_clip(_speech(), CLIP))
    )
    clip = AudioSegment.from_file(library.CLIPS_DIR / "clip-04.mp3")
    expected = 1000 + library.GAP_MS + len(clip)
    assert abs(len(joined) - expected) < 250
    gap = joined[1150 : 1000 + library.GAP_MS - 100]
    assert gap.dBFS < -40, "the clip must not run into the last word"
    assert joined[1000 + library.GAP_MS :].dBFS > -40


@pytest.mark.asyncio
async def test_a_broken_join_still_reads_the_question(monkeypatch):
    monkeypatch.setattr(library, "_joined", MagicMock(side_effect=RuntimeError))
    assert await library.speech_with_clip(b"voice", CLIP) == b"voice"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, joined", [("audio", True), ("text", False)])
async def test_question_audio_joins_the_clip_only_for_a_sound(
    monkeypatch, kind, joined
):
    async def join(speech, media_url):
        assert media_url == CLIP
        return speech + b"+clip"

    monkeypatch.setattr(tts, "speech_with_clip", join)
    session = _session(current_question_id="q", current_question_text="Who?")
    retriever = MagicMock(get=AsyncMock(return_value=_question("q", kind)))
    service = MagicMock(synthesize_question=AsyncMock(return_value=b"voice"))
    response = await tts.question_audio_response(
        session, MagicMock(), service, retriever, None
    )
    assert response.body == (b"voice+clip" if joined else b"voice")


@pytest.mark.asyncio
async def test_the_sound_button_gets_the_clip_and_nothing_else():
    app = FastAPI()
    app.state.limiter = sounds.limiter
    app.include_router(sounds.router, prefix="/api/v1")
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://t"
    ) as client:
        ok = await client.get(CLIP)
        assert ok.status_code == 200 and ok.headers["content-type"] == "audio/mpeg"
        assert len(ok.content) > 1000
        for name in ("clip-99.mp3", "manifest.json", "..%2Fmanifest.json"):
            assert (await client.get(f"/api/v1/sounds/{name}")).status_code == 404


@pytest.mark.asyncio
async def test_settings_list_credits_every_borrowed_clip():
    """CC BY obliges us to name the author even when the player skips the
    question, so no borrowed clip may be missing from the list."""
    app = FastAPI()
    app.state.limiter = sounds.limiter
    app.include_router(sounds.router, prefix="/api/v1")
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://t"
    ) as client:
        response = await client.get("/api/v1/sound-credits")

    assert response.status_code == 200
    listed = [(c["author"], c["license"]) for c in response.json()["credits"]]
    borrowed = [
        (e["author"], e["license"])
        for e in library.manifest().values()
        if e["license"] != library.OWN_WORK
    ]
    assert borrowed and sorted(listed) == sorted(borrowed)
    assert all(c["source_page"] for c in response.json()["credits"])
