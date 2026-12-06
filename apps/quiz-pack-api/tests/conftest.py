"""Pytest fixtures for quiz-pack-api (issue #33 Task 1.3).

The async fixtures here target `TEST_DATABASE_URL` so the dev DB stays untouched.
Bring up the local stack first: `make dev-db` from `apps/quiz-pack-api/`.

`test_chain` and `make_jws` are promoted from `tests/storekit/conftest.py` so
that the API tests in `tests/api/` can also use them without a re-import.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

# Pin the LLM gateway to `direct` for the whole suite BEFORE loading .env or
# importing the factory. The tests mock canonical provider endpoints
# (api.openai.com, api.anthropic.com) and the model-unavailable fail-safes
# assume direct routing. A host whose .env sets LLM_GATEWAY=openrouter (e.g. the
# agent Mac `mba`, issue #73) would otherwise point the client at openrouter.ai
# so every mock misses → APIConnectionError / non-fail-safe verdicts. Forcing it
# here keeps the suite hermetic and identical across machines.
os.environ["LLM_GATEWAY"] = "direct"
# #195: the topicality classifier defaults ON in prod (founder: every
# generation), which would add an unmocked LLM call to every worker/CLI-built
# pipeline — incl. the order-e2e gate. Pin it off suite-wide, same reason as
# above; its own tests stub the classifier or set the flag explicitly.
os.environ["TOPICALITY_CLASSIFICATION"] = "0"
os.environ["LOCAL_SCOPE_CLASSIFICATION"] = "0"
os.environ["NATURALNESS_CHECK"] = "0"  # #211: same reason, no live LLM call
# The dedup gray-zone judge is default-on too (2026-10-22): pinned off for the
# same reason; its own tests set or clear the flag explicitly.
os.environ["DEDUP_GRAYZONE_JUDGE"] = "0"
os.environ["DEDUP_CROSS_LANGUAGE"] = "0"  # #229, needs the judge anyway
os.environ["PACK_SAME_FACT_JUDGE"] = "0"  # customer in-pack judge, same reason
# #196: with ANTHROPIC_API_KEY set, every Claude chat id routes to the native
# Anthropic API instead of the OpenAI-compatible endpoints these tests mock.
# Blank it BEFORE .env loads (load_dotenv never overrides an existing var) so a
# developer's real key can never turn a test into a paid call; tests that need
# the Anthropic route set a placeholder key explicitly.
os.environ["ANTHROPIC_API_KEY"] = ""

try:
    from dotenv import load_dotenv

    repo_root = Path(__file__).resolve().parents[3]
    load_dotenv(repo_root / ".env", override=False)
except ImportError:
    pass

from app.db.engine import build_engine, normalize_async_url

# Promote storekit fixtures (test_chain, make_jws) so tests/api/ + tests/storekit/
# can use them. The fixtures live in tests/storekit/_chain_fixtures.py (NOT
# tests/storekit/conftest.py) so pytest doesn't try to register the same module
# twice — once via conftest auto-discovery, once via pytest_plugins.
pytest_plugins = ["tests.storekit._chain_fixtures"]


class _UnmockedQaGates:
    def __init__(self, *args, **kwargs) -> None:
        raise AssertionError(
            "gates-v2 would run for real (page fetch + paid fact-check): "
            "pass qa_gates= or patch app.corpus.importer.QaGates"
        )


@pytest.fixture(autouse=True)
def _no_live_qa_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    """#238 F6: an importer run with approval candidates runs the real gates
    (source fetch over the network, the paid OpenAI fact-check). No test may
    do that by accident; a test that wants gates injects a fake."""
    monkeypatch.setattr("app.corpus.importer.QaGates", _UnmockedQaGates)


def _resolve_test_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "TEST_DATABASE_URL (or DATABASE_URL fallback) must be set for db tests."
        )
    return normalize_async_url(url)


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = build_engine(_resolve_test_url())
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest_asyncio.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
