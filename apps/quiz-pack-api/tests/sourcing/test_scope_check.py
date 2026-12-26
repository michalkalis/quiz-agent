"""#228 — the second look that keeps a paid pack on the player's topic.

What matters is that it fails closed: whatever cannot be confirmed as inside
the request must not reach the pack.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.sourcing.scope_check import ScopeChecker
from app.sourcing.topic_planner import TopicPlanner

ITEMS = ["Spiš Castle", "the 1848 revolution", "the legend of Báthory"]


class _Client:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def ainvoke(self, prompt: str):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(content=reply)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("[1, 3]", {0, 2}),
        ("```json\n[1]\n```", {0}),
        ("[]", set()),
        ("[0, 9, 2]", {1}),  # numbers outside the list confirm nothing
        ("all of them fit", set()),
        ('["1"]', set()),
        ("[true]", set()),
        (RuntimeError("provider down"), set()),
        (TimeoutError(), set()),
    ],
)
async def test_only_confirmed_items_pass(reply, expected) -> None:
    checker = ScopeChecker("claude-x", client=_Client(reply))
    assert await checker.inside("Slovak castles and legends", ITEMS) == expected


def _planner(monkeypatch, *replies) -> tuple[TopicPlanner, _Client]:
    client = _Client(*replies)
    monkeypatch.setattr("quiz_shared.llm.factory.chat_available", lambda _m: True)
    monkeypatch.setattr("quiz_shared.llm.factory.chat_model", lambda _m: client)
    return TopicPlanner(), client


@pytest.mark.asyncio
async def test_angles_outside_the_request_are_thrown_away(monkeypatch) -> None:
    planner, client = _planner(
        monkeypatch,
        '["Spiš Castle", "the 1848 revolution", "the legend of Báthory"]',
        "[1, 3]",
    )
    angles = await planner.propose_angles(
        "hrady a legendy", "sk", 3, ["Bojnice"], ["Kto postavil Bojnice?"]
    )
    assert angles == ["Spiš Castle", "the legend of Báthory"]
    # The planner must know what is used up, and that Slovak means mostly, not
    # only, Slovak castles (founder 2026-11-05).
    assert "Bojnice" in client.prompts[0]
    assert "Kto postavil Bojnice?" in client.prompts[0]
    assert "Slovakia" in client.prompts[0]


@pytest.mark.asyncio
async def test_unchecked_angles_are_never_used(monkeypatch) -> None:
    planner, _ = _planner(monkeypatch, '["Spiš Castle"]', RuntimeError("down"))
    assert await planner.propose_angles("hrady", "sk", 1, [], []) is None


@pytest.mark.asyncio
async def test_english_has_no_home_country(monkeypatch) -> None:
    planner, client = _planner(monkeypatch, '["Windsor Castle"]', "[1]")
    assert await planner.propose_angles("castles", "en", 1, [], []) == ["Windsor Castle"]
    assert "two thirds" not in client.prompts[0]
