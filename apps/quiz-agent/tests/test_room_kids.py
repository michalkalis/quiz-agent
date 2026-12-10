"""#257 — a kids topic in a game together (server part).

Why it matters: the founder wants families to play a kids topic together, but
(1) the same round rules as solo (band pool, round size, 409 on an empty
topic), (2) never a winner, an order by score or awards for children, and
(3) a build that cannot show such a game must be refused up front, with the
refusal text released builds already turn into "update the app", not a
misleading "game is full".
"""

from __future__ import annotations

import pytest
from app import app_switches
from app.analytics.recorder import app_version_var
from app.rooms import rounds
from app.rooms.service import OLD_BUILD
from quiz_shared.models.room import RoomGame

from .test_room_play import MCQ, Retriever, _h, game  # noqa: F401, F811  (fixture)

pytestmark = pytest.mark.asyncio

BAND, TOPIC = "kids_4_6", "family-dinosaurs"
NEW, OLD = "1.4 (97)", "1.3 (96)"
POOL = [f"k{i}" for i in range(8)]


@pytest.fixture(autouse=True)
def _kids_env(monkeypatch):
    token = app_version_var.set(NEW)
    _switches(monkeypatch, family_mode_enabled=True, family_mode_enabled_app_store=True)
    pool = {"ids": list(POOL)}

    async def band_pool_ids(self, session):
        return list(pool["ids"])

    monkeypatch.setattr(Retriever, "band_pool_ids", band_pool_ids, raising=False)
    yield pool
    app_version_var.reset(token)


def _switches(monkeypatch, **on):
    async def _overrides(_sessionmaker):
        return {k: "true" if v else "false" for k, v in on.items()}

    monkeypatch.setattr(app_switches, "cached_overrides", _overrides)


async def _kids_room(game, guests=("jana",), band=BAND, channel=None, **create):  # noqa: F811
    """What the host's app does: a banded session, then the room on it."""
    session = await game.sessions.create_session(user_id="host", max_questions=6)
    session.age_band, session.category = band, TOPIC
    session.preferred_categories = [TOPIC]
    await game.sessions.update_session(session)
    game.session_id = session.session_id
    r = await game.c.post(
        "/api/v1/rooms",
        json={"session_id": session.session_id, "host_name": "Michal", **create},
        headers={**_h("host"), **({"X-Build-Channel": channel} if channel else {})},
    )
    if r.status_code != 200:
        return r
    game.room_id, token = r.json()["room_id"], r.json()["join_token"]
    game.token = token
    for g in guests:
        j = await game.c.post(
            "/api/v1/rooms/join",
            json={"display_name": g.title(), "join_token": token},
            headers=_h(g),
        )
        assert j.status_code == 200, j.text
    return r


async def _token(game):  # noqa: F811
    return (await game.service.store.get(game.room_id, rounds.now())).join_token


# --- creating -----------------------------------------------------------------


async def test_a_kids_room_is_allowed_when_family_mode_is_on_and_remembers_it(game):  # noqa: F811
    r = await _kids_room(game)
    assert r.status_code == 200
    state = await game.state("jana")  # a guest sees the topic in the lobby
    assert state["status"] == "lobby" and state["ranked"] is False
    assert state["age_band"] == BAND
    assert state["topic"] == {"key": TOPIC, "name": "Dinosaurs"}


async def test_a_kids_room_is_refused_when_family_mode_is_off(game, monkeypatch):  # noqa: F811
    _switches(monkeypatch, family_mode_enabled=False)
    r = await _kids_room(game)
    assert r.status_code == 403 and r.json()["detail"] == "Family mode is not available"


async def test_a_kids_room_outside_the_app_store_needs_the_testflight_header(
    game, monkeypatch
):  # noqa: F811
    """Production has the App Store switch off: the beta app must say who it is.

    The fixture turns the App Store switch on, which hid that the room call
    never sent `X-Build-Channel` (every beta kids room got a 403).
    """
    _switches(
        monkeypatch, family_mode_enabled=True, family_mode_enabled_app_store=False
    )
    refused = await _kids_room(game)
    assert (
        refused.status_code == 403
        and refused.json()["detail"] == "Family mode is not available"
    )
    allowed = await _kids_room(game, channel="testflight")
    assert allowed.status_code == 200, allowed.text


async def test_an_ordinary_room_says_it_is_ranked_and_has_no_topic(game):  # noqa: F811
    await game.setup(start=False)
    state = await game.state()
    assert state["ranked"] is True
    assert "age_band" not in state and "topic" not in state


async def test_the_topic_is_named_in_the_session_language(game):  # noqa: F811
    await _kids_room(game)
    s = await game.sessions.get_session(game.session_id)
    s.language = "sk"
    await game.sessions.update_session(s)
    assert (await game.state())["topic"]["name"] == "Dinosaury"


async def test_a_stored_room_without_the_new_fields_still_loads():
    """Rooms live in the session store across deploys: old JSON must load."""
    stored = RoomGame.model_validate({"reveal_mode": "question", "builds": {"p": 90}})
    assert stored.age_band is None and stored.topic is None


# --- starting -----------------------------------------------------------------


async def test_start_serves_a_family_round_from_the_band_pool(game):  # noqa: F811
    await _kids_room(game)
    r = await game.c.post(
        f"/api/v1/sessions/{game.session_id}/start", json={}, headers=_h("host")
    )
    assert r.status_code == 200, r.text
    stored = await game.sessions.get_session(game.session_id)
    assert len(stored.fixed_question_ids) == 6  # the 4-6 round size, as solo
    assert set(stored.fixed_question_ids) <= set(POOL)
    assert stored.max_questions == 6


async def test_an_empty_topic_is_the_same_409_as_solo(game, _kids_env):  # noqa: F811
    _kids_env["ids"].clear()
    await _kids_room(game)
    r = await game.c.post(
        f"/api/v1/sessions/{game.session_id}/start", json={}, headers=_h("host")
    )
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "family_topic_empty"


# --- old builds ---------------------------------------------------------------


async def test_an_old_build_cannot_join_and_gets_the_text_old_apps_understand(game):  # noqa: F811
    await _kids_room(game, guests=())
    app_version_var.set(OLD)
    j = await game.c.post(
        "/api/v1/rooms/join",
        json={"display_name": "Old", "join_token": game.token},
        headers=_h("jana"),
    )
    assert j.status_code == 409
    # Released builds map exactly this string to "update the app".
    assert j.json()["detail"] == (
        "Everyone needs the latest app to play a pack that is still being made"
    )


async def test_an_old_build_cannot_host_a_kids_room(game):  # noqa: F811
    app_version_var.set(OLD)
    r = await _kids_room(game)
    assert r.status_code == 409 and r.json()["detail"] == OLD_BUILD


async def test_the_build_switch_zero_turns_the_check_off(game, monkeypatch):  # noqa: F811
    async def overrides(_):
        return {
            "family_mode_enabled": "true",
            "family_mode_enabled_app_store": "true",
            "room_kids_min_build": "0",
        }

    monkeypatch.setattr(app_switches, "cached_overrides", overrides)
    app_version_var.set(OLD)
    assert (await _kids_room(game)).status_code == 200


async def test_the_default_refuses_every_build_in_the_field():
    """96 is the newest released build; the default must be above it."""
    assert app_switches.env_values(app_switches.Settings())["room_kids_min_build"] > 96


async def test_the_host_cannot_move_the_room_to_kids_content_with_an_old_member(game):  # noqa: F811
    """A member on an old build (joined an ordinary game) would be pulled into
    a game they cannot show."""
    await game.setup(guests=(), start=False)
    app_version_var.set(OLD)
    await game.c.post(
        "/api/v1/rooms/join",
        json={
            "display_name": "Old",
            "join_token": await _token(game),
        },
        headers=_h("jana"),
    )
    app_version_var.set(NEW)
    kids = await game.sessions.create_session(user_id="host", max_questions=6)
    kids.age_band, kids.category = BAND, TOPIC
    await game.sessions.update_session(kids)
    r = await game.c.post(
        "/api/v1/rooms",
        json={
            "session_id": kids.session_id,
            "host_name": "Michal",
            "room_id": game.room_id,
        },
        headers=_h("host"),
    )
    assert r.status_code == 409 and r.json()["detail"] == OLD_BUILD


async def test_an_ordinary_room_still_takes_old_builds(game):  # noqa: F811
    await game.setup(guests=(), start=False)
    app_version_var.set(OLD)
    j = await game.c.post(
        "/api/v1/rooms/join",
        json={"display_name": "Old", "join_token": await _token(game)},
        headers=_h("jana"),
    )
    assert j.status_code == 200


# --- the end ------------------------------------------------------------------


async def _finish(game, who_right):  # noqa: F811
    await game.post("open", question_id="q_mcq")
    for who, text in who_right:
        assert (await game.answer(who, "q_mcq", text)).status_code == 200
    return (await game.post("next")).json()


async def test_a_kids_game_ends_unranked_in_join_order_without_awards(game, _kids_env):  # noqa: F811
    """Children must not see a winner: the one who knew it joined LAST, yet
    the table keeps join order, ranks nobody and gives no awards."""
    _kids_env["ids"][:] = ["k0"]  # a one-question round
    await _kids_room(game, guests=("jana", "peto"))
    start = await game.c.post(
        f"/api/v1/sessions/{game.session_id}/start", json={}, headers=_h("host")
    )
    assert start.status_code == 200, start.text
    end = await _finish(game, [("host", "a"), ("jana", "a"), ("peto", "b")])
    assert end["status"] == "finished" and end["ranked"] is False
    ids = [await game.pid(w) for w in ("host", "jana", "peto")]
    assert [r["participant_id"] for r in end["ranking"]] == ids
    assert {r["rank"] for r in end["ranking"]} == {0}
    assert end["ranking"][2]["correct_count"] == 1  # peto knew it, shown anyway
    assert "awards" not in end
    assert end["age_band"] == BAND


async def test_an_ordinary_game_still_ranks_by_score(game):  # noqa: F811
    app_version_var.set(None)  # the test usage double has no voice-only switches
    await game.setup(max_questions=1)
    await game.post("open", question_id="q_mcq")
    for who, text in [("host", "a"), ("jana", "b"), ("peto", "a")]:
        await game.answer(who, "q_mcq", text)
    end = (await game.post("next")).json()
    assert end["ranked"] is True
    assert end["ranking"][0]["participant_id"] == await game.pid("jana")
    assert [r["rank"] for r in end["ranking"]] == [1, 2, 3]
