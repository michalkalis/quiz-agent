"""Selection logic of the one-off #263 repair (scripts/reboost_tts_cache.py).

Why it matters: boosting is NOT idempotent. A clip boosted twice is clipped
into distortion, while a quiet clip we wrongly skip stays quiet for players
forever. So the tests pin: only the window is touched, an already-loud or
already-marked clip is never boosted again, and a second run is a no-op.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parents[3] / "scripts" / "reboost_tts_cache.py"
_spec = importlib.util.spec_from_file_location("reboost_tts_cache", _path)
rb = importlib.util.module_from_spec(_spec)
sys.modules["reboost_tts_cache"] = rb
_spec.loader.exec_module(rb)

SINCE = rb.parse_time("2026-12-04T00:00:00Z")
UNTIL = rb.parse_time("2026-12-14T13:30:00Z")
IN = datetime(2026, 12, 8, tzinfo=timezone.utc)


def clip(peak: float) -> bytes:
    """Fake MP3: ID3 magic + the peak it 'measures' as."""
    return b"ID3" + str(peak).encode()


def measure(data: bytes) -> float:
    return float(data[3:])


def boost(data: bytes) -> bytes:
    # Like the service: bring the peak to ~0 dBFS. Boosting again changes nothing
    # audible except clipping, which is exactly what must never happen.
    return clip(-0.1)


class FakeBucket:
    def __init__(self) -> None:
        self.objs: dict[str, tuple[bytes, dict, datetime]] = {}
        self.boost_calls = 0

    def add(self, key, peak, when=IN, meta=None, raw=None):
        self.objs[key] = (raw if raw is not None else clip(peak), meta or {}, when)

    def list(self, prefix):
        return [
            rb.Obj(k, v[2])
            for k, v in sorted(self.objs.items())
            if k.startswith(prefix)
        ]

    def get(self, key):
        d, m, _ = self.objs[key]
        return d, dict(m)

    def put(self, key, data, metadata):
        self.objs[key] = (data, dict(metadata), datetime.now(timezone.utc))

    def copy(self, src, dst):
        d, m, w = self.objs[src]
        self.objs[dst] = (d, dict(m), w)


def go(bucket, apply):
    def counting_boost(d):
        bucket.boost_calls += 1
        return boost(d)

    return rb.run(
        bucket, SINCE, UNTIL, apply=apply, measure=measure, boost=counting_boost
    )


def statuses(report):
    return {r.key: r.status for r in report["results"]}


def test_only_the_window_is_touched():
    # A clip outside the window was boosted correctly; touching it would clip it.
    b = FakeBucket()
    b.add("questions/old", -20, when=datetime(2026, 12, 3, 23, tzinfo=timezone.utc))
    b.add("questions/new", -20, when=datetime(2026, 12, 14, 14, tzinfo=timezone.utc))
    b.add("questions/in", -20)
    s = statuses(go(b, apply=True))
    assert s == {"questions/in": "boosted"}
    assert b.objs["questions/old"][0] == clip(-20)


def test_already_loud_clip_is_skipped():
    # A double boost clips the audio: a clip at the threshold is not boosted.
    b = FakeBucket()
    b.add("questions/loud", rb.LOUD_PEAK_DBFS)
    b.add("questions/quiet", rb.LOUD_PEAK_DBFS - 0.5)
    s = statuses(go(b, apply=True))
    assert s["questions/loud"] == "loud"
    assert s["questions/quiet"] == "boosted"  # a skipped quiet clip would stay quiet


def test_marked_clip_is_skipped():
    b = FakeBucket()
    b.add("questions/done", -20, meta={"boosted": "1"})
    assert statuses(go(b, apply=True)) == {"questions/done": "marked"}
    assert b.boost_calls == 0


def test_second_run_never_boosts_twice():
    b = FakeBucket()
    b.add("questions/a", -20)
    b.add("static/b", -15)
    go(b, apply=True)
    first_calls = b.boost_calls
    again = statuses(go(b, apply=True))
    assert b.boost_calls == first_calls == 2
    assert set(again.values()) <= {"marked", "out_of_window"}


def test_dry_run_writes_nothing():
    b = FakeBucket()
    b.add("questions/a", -20)
    before = dict(b.objs)
    rep = go(b, apply=False)
    assert b.objs == before
    text, code = rb.summarize(rep, apply=False)
    assert "to boost: 1" in text and code == 0


def test_backup_made_before_overwrite_and_restore_undoes_it():
    b = FakeBucket()
    b.add("questions/a", -20)
    go(b, apply=True)
    assert b.objs[rb.BACKUP_PREFIX + "questions/a"][0] == clip(-20)
    assert b.objs["questions/a"][1] == {"boosted": "1"}
    text, code = rb.restore(b)
    assert code == 0 and b.objs["questions/a"][0] == clip(-20)
    assert b.objs["questions/a"][1] == {}


def test_failures_are_listed_and_exit_non_zero():
    # A non-MP3 body or a boost that silently returned the input must be loud.
    b = FakeBucket()
    b.add("questions/ogg", 0, raw=b"OggS....")
    b.add("questions/ok", -20)
    rep = rb.run(b, SINCE, UNTIL, apply=True, measure=measure, boost=lambda d: d)
    text, code = rb.summarize(rep, apply=True)
    assert (
        code == 1 and "FAILED questions/ogg" in text and "FAILED questions/ok" in text
    )


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_real_service_boost_raises_a_quiet_clip_once():
    from pydub.generators import Sine

    import io

    buf = io.BytesIO()
    (Sine(440).to_audio_segment(duration=500) - 25).export(buf, format="mp3")
    data = buf.getvalue()
    assert rb.sniff_container(data) == "mp3"
    before = rb.peak_dbfs(data)
    assert before < rb.LOUD_PEAK_DBFS
    after = rb.peak_dbfs(rb.service_boost(data))
    assert after >= rb.LOUD_PEAK_DBFS  # so a second run skips it as loud
