"""A reel that Facebook published must not be reported as failed.

Why: on 2026-11-22 and 2026-11-29 the reel went live on the Page, but the
first status read answered "object does not exist" (Graph code 100) and the
hourly publish run turned red. A red run means "a post failed" to whoever
watches the channel, so a brief unreadable moment must count as "not ready".
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import fb_pages

NOT_READABLE = 'GET 1: 400 {"error":{"message":"Unsupported get request.","code":100}}'
POST = {"media_urls": ["https://cdn.example/reel.mp4"], "caption": "c"}


class FakeUpload:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b'{"success": true}'


@pytest.fixture
def graph(monkeypatch):
    reads = []

    def call(method, path, token, **params):
        if method == "POST":
            return {"video_id": "1"}
        reads.append(path)
        answer = graph.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    graph.answers = []
    monkeypatch.setattr(fb_pages, "call", call)
    monkeypatch.setattr(
        fb_pages.urllib.request, "urlopen", lambda *a, **k: FakeUpload()
    )
    monkeypatch.setattr(fb_pages.time, "sleep", lambda s: None)
    return graph


def test_reel_unreadable_right_after_publish_still_succeeds(graph):
    graph.answers = [
        RuntimeError(NOT_READABLE),
        {
            "status": {"publishing_phase": {"status": "complete"}},
            "permalink_url": "https://fb/reel/1",
        },
    ]
    assert fb_pages.publish_reel(POST, "page", "token") == "https://fb/reel/1"


def test_other_graph_errors_still_fail_the_run(graph):
    graph.answers = [
        RuntimeError('GET 1: 400 {"error":{"code":190,"message":"token expired"}}')
    ]
    with pytest.raises(RuntimeError, match="190"):
        fb_pages.publish_reel(POST, "page", "token")


def test_processing_error_still_fails_the_run(graph):
    graph.answers = [{"status": {"video_status": "error"}}]
    with pytest.raises(RuntimeError, match="error"):
        fb_pages.publish_reel(POST, "page", "token")
