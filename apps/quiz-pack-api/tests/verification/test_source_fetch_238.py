"""#238 — question QA gates, F2: our own source fetch (network mocked).

Why it matters: the excerpt and fact checks are only as good as the text they
read. A source we could not read must come back as `unavailable` with a reason
(never as an empty "ok" that a later check would wave through), and the
Wikipedia text must carry its revision so reruns compare the same page.
"""

from __future__ import annotations

import hashlib

import httpx
import pytest
import respx
from app.verification.source_fetch import fetch_source, wikipedia_title

WIKI_API = "https://en.wikipedia.org/w/api.php"
EXTRACT = "The elephant trunk contains up to 150,000 separate muscle fascicles."


def _wiki_json(extract=EXTRACT, missing=False):
    page = {"title": "Elephant", "revisions": [{"revid": 1389002185, "timestamp": "2026-11-30T10:00:00Z"}]}
    if missing:
        page = {"title": "Nope", "missing": True}
    else:
        page["extract"] = extract
    return {"query": {"pages": [page]}}


def test_wikipedia_title_parses_language_and_title():
    assert wikipedia_title("https://cs.wikipedia.org/wiki/Kamenn%C3%BD_most") == ("cs", "Kamenný most")
    assert wikipedia_title("https://en.m.wikipedia.org/wiki/Elephant") == ("en", "Elephant")
    assert wikipedia_title("https://example.com/wiki/Elephant") is None


@respx.mock
async def test_wikipedia_uses_plain_text_extract_with_pinned_revision():
    route = respx.get(WIKI_API).mock(return_value=httpx.Response(200, json=_wiki_json()))
    r = await fetch_source("https://en.wikipedia.org/wiki/Elephant")
    assert r.ok and r.text == EXTRACT
    assert r.revid == 1389002185 and r.revision_at == "2026-11-30T10:00:00Z"
    assert r.content_hash == hashlib.sha256(EXTRACT.encode()).hexdigest()
    params = route.calls.last.request.url.params
    assert params["explaintext"] == "1" and params["titles"] == "Elephant"


@respx.mock
async def test_missing_wikipedia_page_is_unavailable():
    respx.get(WIKI_API).mock(return_value=httpx.Response(200, json=_wiki_json(missing=True)))
    r = await fetch_source("https://en.wikipedia.org/wiki/Nope")
    assert (r.status, r.reason, r.text) == ("unavailable", "wikipedia_missing_page", "")


@respx.mock
async def test_other_page_main_text_via_trafilatura():
    body = "<p>" + " ".join(["Peugeot pepper mills date from 1874 and were made in Valentigney."] * 5) + "</p>"
    html = f"<html><head><title>History</title></head><body><nav>Menu Cart</nav><article>{body}</article></body></html>"
    respx.get("https://example.org/history").mock(
        return_value=httpx.Response(200, html=html)
    )
    r = await fetch_source("https://example.org/history")
    assert r.ok and "pepper mills date from 1874" in r.text
    assert r.revid is None and r.content_hash


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(403, text="bot block"), "http_403"),
        (httpx.Response(404, text="gone"), "http_404"),
        (httpx.Response(200, html="<html><body><div id='app'></div></body></html>"), "no_main_text"),
        (httpx.Response(200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"}), "pdf_not_supported"),
    ],
)
@respx.mock
async def test_unreadable_page_is_unavailable_with_reason(response, reason):
    respx.get("https://example.org/page").mock(return_value=response)
    r = await fetch_source("https://example.org/page")
    assert (r.status, r.reason, r.text) == ("unavailable", reason, "")


@respx.mock
async def test_slow_source_past_timeout_is_unavailable_not_a_crash():
    respx.get("https://slow.example.org/x").mock(side_effect=httpx.ReadTimeout("slow"))
    r = await fetch_source("https://slow.example.org/x")
    assert (r.status, r.reason) == ("unavailable", "timeout")


@respx.mock
async def test_failed_connection_is_unavailable_not_a_crash():
    respx.get("https://down.example.org/x").mock(side_effect=httpx.ConnectError("refused"))
    r = await fetch_source("https://down.example.org/x")
    assert (r.status, r.reason) == ("unavailable", "fetch_error:ConnectError")


async def test_non_http_url_is_unavailable_without_network():
    assert (await fetch_source("")).reason == "not_http_url"
    assert (await fetch_source("ftp://x.org/a")).reason == "not_http_url"
