"""A post the founder did not approve for Facebook must never land there.

Why: every reel is copied to the account's Facebook Page by default. The drawn
stories were planned for Instagram, YouTube and TikTok only, and a post that
is already public on the wrong channel cannot be taken back unseen.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import publish_due


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def run(post):
        monkeypatch.setattr(publish_due, "due_posts", lambda now: [(post, False)])
        monkeypatch.setattr(
            publish_due,
            "publish_to",
            lambda target, post, *a: calls.append(target) or 0,
        )
        assert publish_due.main(dry_run=False) == 0
        return calls

    return run


def test_post_kept_off_facebook_still_goes_to_instagram(sent):
    assert sent({"key": "k", "format": "story", "facebook": False}) == ["ig"]


def test_reels_without_the_setting_still_go_to_both(sent):
    assert sent({"key": "k", "format": "sound"}) == ["ig", "fb"]


def test_carousel_stays_instagram_only(sent):
    assert sent({"key": "k", "format": "carousel"}) == ["ig"]
