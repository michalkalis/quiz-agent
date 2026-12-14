"""boost_volume with the real pydub + ffmpeg (no mocks).

Why: since the Python 3.13 upgrade (2026-12-04) pydub could not import
`audioop`, boost_volume swallowed the error and returned the quiet original,
so every synthesized clip reached the player unboosted (#263 — beta feedback
2026-12-14). Speech must reach the player at full level; a silent fallback is
a bug. Every earlier test mocked boost_volume away, so nothing noticed.
"""

import io
import logging
import os
import shutil

import pytest
from app.tts import service
from app.tts.service import TARGET_PEAK_DBFS, boost_volume

if shutil.which("ffmpeg") is None:
    if os.environ.get("CI"):
        raise RuntimeError("ffmpeg is required in CI (pydub mp3 decode/encode)")
    pytest.skip(
        "ffmpeg not installed locally (CI requires it)", allow_module_level=True
    )


def _quiet_tone_mp3(peak_dbfs: float = -30.0) -> bytes:
    from pydub.generators import Sine

    tone = Sine(440).to_audio_segment(duration=1000).apply_gain(peak_dbfs)
    buf = io.BytesIO()
    tone.export(buf, format="mp3", bitrate="64k")
    return buf.getvalue()


def test_boost_volume_brings_quiet_speech_to_target_peak():
    from pydub import AudioSegment

    quiet = _quiet_tone_mp3(-30.0)
    quiet_peak = AudioSegment.from_file(io.BytesIO(quiet), format="mp3").max_dBFS
    assert quiet_peak < -25  # the input really is quiet

    boosted = boost_volume(quiet)

    assert boosted != quiet, "boost_volume fell back to the unboosted original"
    peak = AudioSegment.from_file(io.BytesIO(boosted), format="mp3").max_dBFS
    # Normalised to the target, plus the extra boost (clips at full scale).
    assert peak > TARGET_PEAK_DBFS - 1.5
    assert peak > quiet_peak + 20


def test_dependency_failure_is_reported_once_at_error_level(monkeypatch, caplog):
    """The fallback must stay (speech still plays) but a broken audio stack must
    be loud, once per process, not a warning per clip nobody reads."""
    reported = []
    monkeypatch.setattr(service, "_boost_failure_reported", False)
    monkeypatch.setattr(
        service.sentry_sdk,
        "capture_message",
        lambda m, level=None: reported.append((m, level)),
    )
    monkeypatch.setitem(__import__("sys").modules, "pydub", None)  # import fails

    with caplog.at_level(logging.ERROR, logger=service.logger.name):
        for _ in range(3):
            assert boost_volume(b"original") == b"original"

    assert len(reported) == 1
    assert reported[0][1] == "error"
    assert sum(r.levelno >= logging.ERROR for r in caplog.records) == 1
