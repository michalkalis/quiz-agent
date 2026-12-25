"""#256 task 256.6b — a game together on a custom pack still being made.

Solo already starts a pack once its first batch exists (#182) and waits for
the rest. A room may now too, but only when every phone in it runs a build
that knows the waiting state (founder 2026-12-04): an older build would show
a question that is not there, or end the game early. So the rules guarded
here: refused unless the switch is set and the host and every member are at
or above it; a game that catches up with generation waits instead of ending;
the host's retry serves the next question exactly once; and a room on a
finished pack never waits, whatever its builds.
"""

from __future__ import annotations

import asyncio
from collections import Counter

import pytest

from quiz_shared.models.phase import SessionPhase
from quiz_shared.models.question import Question

from app import app_switches
from app.analytics.recorder import app_version_var
from app.api.routes.rooms import _state
from app.quiz.flow import QuizFlowService
from app.rooms.network import NetTickets
from app.rooms.play import RoomPlay
from app.rooms.service import NOT_FINISHED, NOT_READY, OLD_BUILD, RoomError
from app.rooms.service import RoomService
from app.rooms.store import MemoryRoomStore
from app.session.manager import SessionManager

pytestmark = pytest.mark.asyncio

PACK = "33333333-3333-3333-3333-333333333333"
MIN_BUILD = 120
NEW, OLD = "1.4 (120)", "1.3 (96)"


def _q(n: int) -> Question:
    return Question(
        id=f"q{n}",
        question=f"Question {n}?",
        type="text",
        correct_answer="yes",
        topic="t",
        category="general",
        difficulty="medium",
        language="en",
        pack_id=PACK,
    )


class Pack:
    """The pack worker's side: questions stored so far and its status."""

    def __init__(self, status="generating", stored=1):
        self.status = status
        self.questions = [_q(i) for i in range(1, stored + 1)]

    async def get(self, qid):
        return next((q for q in self.questions if q.id == qid), None)

    async def get_next_question(self, session, **_):
        await asyncio.sleep(0)  # lets a concurrent retry interleave here
        asked = set(session.asked_question_ids)
        return next((q for q in self.questions if q.id not in asked), None)

    async def pack_is_generating(self, pack_id):
        return pack_id == PACK and self.status == "generating"

    async def pack_status(self, pack_id):
        return self.status if pack_id == PACK else None

    async def pack_question_ids(self, pack_id, limit=500):
        return [q.id for q in self.questions] if pack_id == PACK else []


class Usage:
    def __init__(self):
        self.used: Counter = Counter()

    async def check_limit(self, user_id):
        return True, 0, None

    async def record_question(self, user_id):
        self.used[user_id] += 1


class Events:
    def emit(self, *_, **__):
        pass


class Room:
    def __init__(self, pack: Pack):
        self.pack, self.usage = pack, Usage()
        self.sessions = SessionManager()
        store = MemoryRoomStore()
        self.service = RoomService(
            self.sessions,
            store,
            NetTickets("r" * 64),
            Events(),
            pack_status=pack.pack_status,
            pack_questions=pack.pack_question_ids,
        )
        flow = QuizFlowService(
            session_manager=self.sessions,
            input_parser=None,
            question_retriever=pack,
            answer_evaluator=None,
            tts_service=None,
            usage_tracker=self.usage,
            translation_service=None,
            analytics=Events(),
        )
        self.play = self.service.play = RoomPlay(self.sessions, store, flow)
        self.room = None

    async def create(self, build=NEW, min_build=MIN_BUILD, pack_id=PACK, room_id=None):
        session = await self.sessions.create_session(user_id="host", max_questions=10)
        session.pack_id = pack_id
        await self.sessions.update_session(session)
        app_version_var.set(build)
        self.room, _ = await self.service.create(
            session.session_id,
            "host",
            "Mia",
            {},
            allow_pack=True,
            room_id=room_id,
            partial_pack_min_build=min_build,
        )
        return self.room

    async def join(self, who, build=NEW):
        app_version_var.set(build)
        return await self.service.join(self.room, who, who.title())

    async def session(self):
        return await self.sessions.get_session(self.room.session_id)

    async def start(self):
        """What /sessions/{id}/start does for a room: the first question."""
        session = await self.session()
        session.transition(to=SessionPhase.ASKING, caller="test.start")
        await self.play._advance(session)

    async def reveal(self):
        session = await self.session()
        session.room_game.current.closed = True
        await self.sessions.update_session(session)

    async def next(self):
        app_version_var.set(NEW)
        await self.play.next(self.room.room_id, "host")

    async def view(self):
        session = await self.session()
        host = session.participants[0]
        return _state(self.room.room_id, session, host, since=None).model_dump(
            exclude_none=True
        )


@pytest.fixture(autouse=True)
def _reset_build():
    token = app_version_var.set(None)
    yield
    app_version_var.reset(token)


# --- who may start a pack still being made -----------------------------------


@pytest.mark.parametrize(
    "build, min_build",
    [
        (NEW, None),  # switch off: today's rule, only a finished pack
        (OLD, MIN_BUILD),  # the host's build cannot show the waiting state
        (None, MIN_BUILD),  # no header: an unknown build counts as old
    ],
)
async def test_refused_without_the_switch_or_on_an_old_host_build(build, min_build):
    room = Room(Pack())
    with pytest.raises(RoomError) as e:
        await room.create(build=build, min_build=min_build)
    # The exact refusal released builds already know and show.
    assert (e.value.status, e.value.detail) == (422, NOT_FINISHED)


async def test_a_failed_pack_is_always_refused():
    room = Room(Pack(status="failed", stored=3))
    with pytest.raises(RoomError) as e:
        await room.create()
    assert (e.value.status, e.value.detail) == (422, NOT_FINISHED)


async def test_a_pack_with_no_stored_question_yet_is_refused():
    # /start would find nothing to ask: the game must not open empty.
    room = Room(Pack(stored=0))
    with pytest.raises(RoomError) as e:
        await room.create()
    assert (e.value.status, e.value.detail) == (409, NOT_READY)


async def test_the_first_batch_is_enough_on_a_new_build():
    room = Room(Pack(stored=1))
    await room.create()
    session = await room.session()
    assert session.room_game.pack_min_build == MIN_BUILD
    assert list(session.room_game.builds.values()) == [MIN_BUILD]


async def test_a_member_on_an_old_build_blocks_moving_the_room_to_such_a_pack():
    """Play again / other content in the lobby moves everyone in the room:
    one old phone among them would be stranded, so the move is refused and
    the room stays where it was."""
    room = Room(Pack())
    first = await room.create(pack_id=None)  # a normal round: any build joins
    await room.join("jana", build=OLD)
    with pytest.raises(RoomError) as e:
        await room.create(room_id=first.room_id)
    assert (e.value.status, e.value.detail) == (409, OLD_BUILD)
    old = await room.sessions.get_session(first.session_id)
    assert old.room_code == first.room_id and len(old.participants) == 2


async def test_members_on_new_builds_move_into_such_a_pack():
    room = Room(Pack())
    first = await room.create(pack_id=None)
    await room.join("jana", build=NEW)
    moved = await room.create(room_id=first.room_id)
    session = await room.sessions.get_session(moved.session_id)
    assert [p.display_name for p in session.participants] == ["Mia", "Jana"]


async def test_a_late_joiner_on_an_old_build_is_refused_only_while_generating():
    pack = Pack()
    room = Room(pack)
    await room.create()
    with pytest.raises(RoomError) as e:
        await room.join("jana", build=OLD)
    assert (e.value.status, e.value.detail) == (409, OLD_BUILD)
    await room.join("peto", build=NEW)
    # Finished meanwhile: the room never waits any more, so any build may join.
    pack.status = "complete"
    await room.join("jana", build=OLD)


# --- waiting for the next question --------------------------------------------


async def test_catching_up_with_generation_waits_instead_of_ending():
    room = Room(Pack(stored=1))
    await room.create()
    await room.join("jana")
    await room.start()
    await room.reveal()
    await room.next()

    session = await room.session()
    assert session.phase == SessionPhase.ASKING
    assert session.room_game.finished_reason is None
    view = await room.view()
    assert view["awaiting_question"] is True and view["status"] == "playing"
    # No current question anywhere: nothing can be answered, paused or read.
    assert "question" not in view and "round" not in view
    assert session.current_question_id is None
    with pytest.raises(RoomError) as e:
        await room.play.answer(room.room.room_id, "jana", "q1", "yes")
    assert e.value.status == 409
    with pytest.raises(RoomError):
        await room.play.pause(room.room.room_id, "host", True)


async def test_a_retry_with_nothing_new_changes_nothing():
    room = Room(Pack(stored=1))
    await room.create()
    await room.start()
    await room.reveal()
    await room.next()
    before = (await room.session())._store_version
    await room.next()
    # Same version: polling phones see no change, nothing was charged.
    assert (await room.session())._store_version == before


async def test_the_hosts_retry_serves_the_new_question():
    pack = Pack(stored=1)
    room = Room(pack)
    await room.create()
    await room.start()
    await room.reveal()
    await room.next()
    pack.questions.append(_q(2))
    await room.next()

    view = await room.view()
    assert "awaiting_question" not in view
    assert view["round"]["question_id"] == "q2" and view["round"]["number"] == 2


async def test_two_retries_at_once_serve_one_question():
    """A retried request (lost reply, double tap) must not skip a question or
    serve it twice; the second finds the question open and is refused like
    a double tap of Next today."""
    pack = Pack(stored=1)
    room = Room(pack)
    await room.create()
    await room.start()
    await room.reveal()
    await room.next()
    pack.questions += [_q(2), _q(3)]

    results = await asyncio.gather(room.next(), room.next(), return_exceptions=True)
    refused = [r for r in results if isinstance(r, RoomError)]
    assert len(refused) == 1 and refused[0].status == 409

    session = await room.session()
    assert session.asked_question_ids == ["q1", "q2"]
    assert [r.question_id for r in session.room_game.rounds] == ["q1", "q2"]
    # A custom pack is paid content: serving from it never touches the quota.
    assert room.usage.used == Counter()


async def test_generation_ending_with_nothing_new_finishes_the_game():
    pack = Pack(stored=1)
    room = Room(pack)
    await room.create()
    await room.start()
    await room.reveal()
    await room.next()
    pack.status = "complete"
    await room.next()

    view = await room.view()
    assert view["status"] == "finished"
    assert view["finished_reason"] == "no_more_questions"
    # The final screen shows the last question as today, without the wait.
    assert "awaiting_question" not in view and view["round"]["question_id"] == "q1"


async def test_the_game_is_not_capped_at_the_count_stored_at_start():
    """The session's cap is the pack's ordered size (set when the session was
    made, ``sessions.create``), not the one question stored at start."""
    pack = Pack(stored=1)
    room = Room(pack)
    await room.create()
    await room.start()
    for n in (2, 3):
        pack.questions.append(_q(n))
        await room.reveal()
        await room.next()
    assert (await room.session()).asked_question_ids == ["q1", "q2", "q3"]


async def test_a_room_on_a_finished_pack_never_waits():
    """Old builds play finished packs; they must never meet the waiting
    state, even if the pack reports generating again later."""
    pack = Pack(status="complete", stored=1)
    room = Room(pack)
    await room.create(build=OLD, min_build=None)
    await room.join("jana", build=OLD)
    await room.start()
    assert "awaiting_question" not in await room.view()
    pack.status = "generating"
    await room.reveal()
    await room.next()
    view = await room.view()
    assert view["finished_reason"] == "no_more_questions"
    assert "awaiting_question" not in view


async def test_the_switch_takes_a_build_number():
    key = "room_partial_pack_min_build"
    assert app_switches.encode(key, " 120 ") == "120"
    assert app_switches.encode(key, None) is None
    with pytest.raises(ValueError):
        app_switches.encode(key, "1.4")
