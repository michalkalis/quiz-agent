"""#238 — question QA gates, F2: fetch a question's source ourselves.

The verifier used to judge `source_url` / `source_excerpt` that the model
produced itself. Here our code fetches the page:

- Wikipedia: MediaWiki API plain-text extract with the pinned revision id, so
  a dry run and a later write compare the same text even if the article
  changes in between.
- Any other page: main text via trafilatura. No browser fallback (Playwright
  is not a dependency of this app); a JS-only page, a PDF, a block or an error
  comes back as an `unavailable` result with the reason, never as a pass.

Deterministic, no LLM. Wiring into the approval path is a later plan step.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import unquote, urlsplit

import httpx
import trafilatura

from app.sourcing.wikipedia_source import USER_AGENT

TIMEOUT_S = 20.0


@dataclass(frozen=True)
class FetchedSource:
    url: str
    status: str  # "ok" | "unavailable"
    reason: str = ""  # why unavailable (http_404, timeout, no_main_text, pdf, ...)
    text: str = ""
    revid: int | None = None  # Wikipedia revision the text comes from
    revision_at: str | None = None  # Wikipedia revision timestamp
    fetched_at: str = ""
    content_hash: str = ""  # sha256 of `text`

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _ok(url: str, text: str, **kw) -> FetchedSource:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return FetchedSource(url, "ok", text=text, fetched_at=_now(), content_hash=digest, **kw)


def _unavailable(url: str, reason: str) -> FetchedSource:
    return FetchedSource(url, "unavailable", reason=reason, fetched_at=_now())


def wikipedia_title(url: str) -> tuple[str, str] | None:
    """(language, title) for a `<lang>.wikipedia.org/wiki/<Title>` URL, else None."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host.endswith(".wikipedia.org") or not parts.path.startswith("/wiki/"):
        return None
    lang = host.split(".")[0]
    if lang in ("www", "m"):
        lang = "en"
    title = unquote(parts.path[len("/wiki/"):]).replace("_", " ")
    return (lang, title) if title else None


async def _fetch_wikipedia(client: httpx.AsyncClient, url: str, lang: str, title: str) -> FetchedSource:
    resp = await client.get(
        f"https://{lang}.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "prop": "extracts|revisions",
            "explaintext": "1",
            "rvprop": "ids|timestamp",
            "titles": title,
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
        },
    )
    if resp.status_code >= 400:
        return _unavailable(url, f"http_{resp.status_code}")
    pages = resp.json().get("query", {}).get("pages", [])
    page = pages[0] if pages else {}
    text = page.get("extract") or ""
    if page.get("missing") or not text.strip():
        return _unavailable(url, "wikipedia_missing_page")
    rev = (page.get("revisions") or [{}])[0]
    return _ok(url, text, revid=rev.get("revid"), revision_at=rev.get("timestamp"))


async def _fetch_page(client: httpx.AsyncClient, url: str) -> FetchedSource:
    resp = await client.get(url)
    if resp.status_code >= 400:
        return _unavailable(url, f"http_{resp.status_code}")
    ctype = resp.headers.get("content-type", "").lower()
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        return _unavailable(url, "pdf_not_supported")
    text = trafilatura.extract(resp.text, include_comments=False, include_tables=True) or ""
    if not text.strip():
        # Usually a JS-rendered page or a cookie wall; no browser fallback here.
        return _unavailable(url, "no_main_text")
    return _ok(url, text)


async def fetch_source(url: str, client: httpx.AsyncClient | None = None) -> FetchedSource:
    """Fetch the text behind `url`. Never raises for network/HTTP problems."""
    if not url or urlsplit(url).scheme not in ("http", "https"):
        return _unavailable(url or "", "not_http_url")
    own = client is None
    client = client or httpx.AsyncClient(
        timeout=TIMEOUT_S, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    )
    try:
        wiki = wikipedia_title(url)
        if wiki:
            return await _fetch_wikipedia(client, url, *wiki)
        return await _fetch_page(client, url)
    except httpx.TimeoutException:
        return _unavailable(url, "timeout")
    except (httpx.HTTPError, ValueError) as exc:  # connection refused, DNS, bad JSON
        return _unavailable(url, f"fetch_error:{type(exc).__name__}")
    finally:
        if own:
            await client.aclose()
