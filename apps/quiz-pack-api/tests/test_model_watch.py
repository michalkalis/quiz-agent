"""infra/ci/model_watch.py: the daily "do our models still exist" check.

Why: OpenAI retired gpt-5-mini on 2026-12-12 and every custom pack order
failed for a day before anyone noticed. No network here (httpx.MockTransport).
"""

import importlib.util
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "infra" / "ci" / "model_watch.py"
spec = importlib.util.spec_from_file_location("model_watch", SCRIPT)
mw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mw)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_GATEWAY", "openrouter")


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _catalog_of_everything_in_use(monkeypatch):
    """Handler where OpenAI + OpenRouter list every model the code uses."""
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    remap = mw.remap_table()
    used = [mw.route(m, remap, "openrouter") for m in mw.collect()]

    def handler(req):
        if "openai.com" in req.url.host:
            ids = [i for p, i in used if p == "openai"]
            return httpx.Response(
                200, json={"data": [{"id": i, "created": 1} for i in ids]}
            )
        if "openrouter" in req.url.host:
            ids = [i for p, i in used if p == "openrouter"]
            return httpx.Response(
                200, json={"data": [{"id": i, "created": 1} for i in ids]}
            )
        return httpx.Response(503)

    return handler, used


def test_in_use_collection_has_the_factcheck_default():
    # The id that was retired on 2026-12-12 must be one this check looks at.
    names = {(m["name"], m["id"]) for m in mw.collect()}
    assert ("FACTCHECK", "gpt-5.6-luna") in names
    assert ("PINNED_FACTCHECK_MODEL", "gpt-5.6-luna") in names


def test_role_env_override_is_checked(monkeypatch):
    monkeypatch.setenv("LLM_ROLE_CRITIQUE", "bedrock:deepseek.v3.2")
    assert ("CRITIQUE", "bedrock:deepseek.v3.2") in {
        (m["name"], m["id"]) for m in mw.collect()
    }


def test_retired_model_is_missing_and_fails_the_run(monkeypatch):
    handler, _ = _catalog_of_everything_in_use(monkeypatch)
    code, text = mw.run("check", _client(handler))
    assert code == 0 and "MISSING" not in text

    def retired(req):  # OpenAI no longer lists the fact-check model
        r = handler(req)
        if "openai.com" in req.url.host:
            data = [m for m in r.json()["data"] if m["id"] != "gpt-5.6-luna"]
            return httpx.Response(200, json={"data": data})
        return r

    code, text = mw.run("check", _client(retired))
    assert code == 1
    assert "gpt-5.6-luna [FACTCHECK, PINNED_FACTCHECK_MODEL] MISSING" in text


def test_unreachable_or_keyless_provider_is_not_checked_not_failed(monkeypatch):
    handler, _ = _catalog_of_everything_in_use(monkeypatch)

    def openai_down(req):
        return httpx.Response(503) if "openai.com" in req.url.host else handler(req)

    code, text = mw.run("check", _client(openai_down))
    assert code == 0
    assert "## openai: NOT CHECKED, unreachable" in text  # visible, not silent
    assert (
        "## elevenlabs: NOT CHECKED, no key (secret ELEVENLABS_API_KEY missing)" in text
    )


def test_news_lists_only_recent_models(monkeypatch):
    now = 1_000_000_000

    def handler(req):
        data = [
            {"id": "openai/new-one", "created": now - 86400},
            {"id": "openai/old-one", "created": now - 30 * 86400},
        ]
        return httpx.Response(200, json={"data": data})

    code, text = mw.run("news", _client(handler), now=now)
    assert code == 1  # the stub catalog lacks our models: news mode fails on that too
    assert "openai/new-one" in text and "openai/old-one" not in text
