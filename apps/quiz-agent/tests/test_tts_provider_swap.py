"""TTS voice selection and failover.

ElevenLabs (George) is the only configured voice: the founder dropped the
OpenAI backup on 2026-12-27, because OpenAI shuts its voice down on 2027-01-06.
Pinned here:

1. The shipped default has no backup, and a server that still carries the old
   backup setting starts normally.
2. The failover itself, which `TTSService` keeps for a backup passed in.

The provider-namespaced static cache is pinned too: without it a swapped
provider replays the previous vendor's voice out of a warm cache.
"""

import asyncio
import logging

import pytest
from app.tts.cache import TTSCache
from app.tts.service import TTSService
from app.tts.voices import ELEVENLABS_VOICES

pytestmark = pytest.mark.asyncio


class FakeProvider:
    """Records calls so a test can prove which backend actually spoke."""

    def __init__(self, name: str, voice: str, audio: bytes = b"", fails: bool = False):
        self.name = name
        self.default_voice = voice
        self._audio = audio or f"{name}-audio".encode()
        self._fails = fails
        self.calls: list[tuple[str, str]] = []

    async def synthesize(self, text: str, voice: str, style=None) -> bytes:
        self.calls.append((text, voice))
        if self._fails:
            raise RuntimeError(f"{self.name} quota exhausted")
        return self._audio


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    """Keep every test off the real cache dir and off inherited env config."""
    monkeypatch.setenv("TTS_CACHE_DIR", str(tmp_path / "tts_cache"))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    monkeypatch.delenv("TTS_VOICE", raising=False)


class TestBackendSelection:
    async def test_default_is_elevenlabs_george_without_a_backup(self, monkeypatch):
        """The shipped default IS the founder's decision. The production server
        may still carry the old backup setting: it must not bring back a voice
        that OpenAI has shut down, nor stop the server from starting."""
        monkeypatch.setenv("TTS_FALLBACK_PROVIDER", "openai")
        monkeypatch.setenv("OPENAI_TTS_MODEL", "tts-1")
        service = TTSService()

        assert service.provider.name == "elevenlabs"
        assert service.provider.default_voice == ELEVENLABS_VOICES["george"]
        assert service.fallback is None

    async def test_slow_voice_is_not_cut_off_when_nothing_else_can_speak(
        self, monkeypatch
    ):
        """The early cut-off exists to hand over to a backup. Without one it
        would only turn a late question into a silent one: the clip has to
        finish and be cached, so the app's second try plays it."""
        monkeypatch.setattr("app.tts.service.PRIMARY_TTS_TIMEOUT_S", 0.01)
        primary = GatedProvider("elevenlabs", "george-id", audio=b"george-audio")
        service = TTSService(provider=primary)

        read = asyncio.create_task(service.synthesize("Question one."))
        await asyncio.sleep(0.05)
        assert not read.done()
        primary.release.set()

        assert await read == b"george-audio"
        assert service.cache.get("Question one.", "george-id") == b"george-audio"

    async def test_cache_holds_the_whole_corpus_by_default(self, monkeypatch):
        """#200: every evicted question clip is bought again from ElevenLabs.

        The corpus is ~850 MB of clips; the old 100 MB default thrashed. The
        cap must default well above that and stay tunable per deploy.
        """
        monkeypatch.delenv("TTS_CACHE_MAX_MB", raising=False)
        assert TTSService().cache.max_size_bytes >= 1000 * 1024 * 1024

        monkeypatch.setenv("TTS_CACHE_MAX_MB", "200")
        assert TTSService().cache.max_size_bytes == 200 * 1024 * 1024

    async def test_voice_override(self, monkeypatch):
        monkeypatch.setenv("TTS_VOICE", ELEVENLABS_VOICES["alice"])
        assert TTSService().provider.default_voice == ELEVENLABS_VOICES["alice"]

    async def test_unknown_provider_fails_loudly(self, monkeypatch):
        monkeypatch.setenv("TTS_PROVIDER", "coqui")
        with pytest.raises(ValueError, match="Unknown TTS provider"):
            TTSService()


class TestFailover:
    async def test_quota_wall_on_primary_degrades_to_backup_audio(self):
        """A dead ElevenLabs budget must cost the user voice quality, not the question."""
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        backup = FakeProvider("openai", "nova", audio=b"backup-audio")
        service = TTSService(provider=primary, fallback_provider=backup)

        assert await service.synthesize("Which two continents?") == b"backup-audio"
        assert backup.calls == [("Which two continents?", "nova")]

    async def test_backup_is_not_called_while_primary_works(self):
        primary = FakeProvider("elevenlabs", "george-id", audio=b"george-audio")
        backup = FakeProvider("openai", "nova")
        service = TTSService(provider=primary, fallback_provider=backup)

        assert await service.synthesize("Question one.") == b"george-audio"
        assert backup.calls == []

    async def test_both_backends_down_names_both_causes(self):
        """The error has to say which two vendors failed, or triage starts blind."""
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        backup = FakeProvider("openai", "nova", fails=True)
        service = TTSService(provider=primary, fallback_provider=backup)

        with pytest.raises(RuntimeError) as exc:
            await service.synthesize("Question one.")

        assert "elevenlabs" in str(exc.value) and "openai" in str(exc.value)

    async def test_no_backup_configured_surfaces_the_primary_error(self):
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        service = TTSService(provider=primary, fallback_provider=None)

        with pytest.raises(RuntimeError, match="quota exhausted"):
            await service.synthesize("Question one.")

    async def test_fallback_audio_is_cached_under_its_own_voice(self):
        """Primary and backup audio must coexist, so recovery does not evict George.

        They share one cache keyed by (text, voice); if the fallback wrote under
        the primary's key, the next successful ElevenLabs call would serve the
        OpenAI clip instead.
        """
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        backup = FakeProvider("openai", "nova", audio=b"backup-audio")
        service = TTSService(provider=primary, fallback_provider=backup)

        await service.synthesize("Question one.")

        assert service.cache.get("Question one.", "nova") == b"backup-audio"
        assert service.cache.get("Question one.", "george-id") is None


class TestFailoverIsObservable:
    """#180 track G: each failover level must leave a trace, never fail silently.

    The cited failure mode (and the #178 TestFlight pattern): ElevenLabs quota
    gone, the app fell back or went quiet, and nobody could tell from the logs
    which vendor actually spoke. Behaviour alone is not enough — the fallback
    has to be visible to whoever triages the next "no audio" report.
    """

    async def test_level_1_primary_ok_raises_no_alarm(self, caplog):
        """A healthy primary must not spam a fallback warning on every question."""
        primary = FakeProvider("elevenlabs", "george-id", audio=b"george-audio")
        backup = FakeProvider("openai", "nova")
        service = TTSService(provider=primary, fallback_provider=backup)

        with caplog.at_level(logging.WARNING, logger="app.tts.service"):
            await service.synthesize("Question one.")

        assert "falling back" not in caplog.text

    async def test_level_2_fallback_is_logged_with_both_vendor_names(self, caplog):
        """The warning must name who failed and who spoke, or triage starts blind."""
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        backup = FakeProvider("openai", "nova", audio=b"backup-audio")
        service = TTSService(provider=primary, fallback_provider=backup)

        with caplog.at_level(logging.WARNING, logger="app.tts.service"):
            assert await service.synthesize("Question one.") == b"backup-audio"

        fallback_records = [
            r for r in caplog.records if "falling back" in r.getMessage()
        ]
        assert len(fallback_records) == 1
        record = fallback_records[0]
        assert record.levelno == logging.WARNING
        assert "elevenlabs" in record.getMessage() and "openai" in record.getMessage()
        assert "quota exhausted" in record.getMessage()

    async def test_level_3_total_failure_keeps_the_fallback_trace(self, caplog):
        """When both vendors die the caller gets an error AND the log still shows
        the fallback was attempted — the two facts together tell the whole story."""
        primary = FakeProvider("elevenlabs", "george-id", fails=True)
        backup = FakeProvider("openai", "nova", fails=True)
        service = TTSService(provider=primary, fallback_provider=backup)

        with (
            caplog.at_level(logging.WARNING, logger="app.tts.service"),
            pytest.raises(RuntimeError, match="fallback openai"),
        ):
            await service.synthesize("Question one.")

        assert "falling back to openai" in caplog.text
        assert backup.calls == [("Question one.", "nova")]


class TestStaticFeedbackNamespace:
    async def test_switching_provider_does_not_replay_the_old_voice(self, tmp_path):
        """Pre-generated praise clips are keyed by filename, not by voice.

        Without a provider namespace the warm cache would keep answering
        "Nailed it!" in the previous vendor's voice after a swap, mid-quiz,
        while questions came back in the new one.
        """
        cache_dir = str(tmp_path / "shared_cache")
        openai_cache = TTSCache(cache_dir=cache_dir, provider="openai")
        openai_cache.set_static_feedback("correct", 0, b"nova-nailed-it")

        elevenlabs_cache = TTSCache(cache_dir=cache_dir, provider="elevenlabs")

        assert elevenlabs_cache.get_static_feedback("correct", 0) is None
        assert openai_cache.get_static_feedback("correct", 0) == b"nova-nailed-it"


class TestGenericSynthesizeRequestVoice:
    async def test_recap_request_without_voice_uses_the_primary_voice(self):
        """`POST /tts/synthesize` (recap narration) must not pin a vendor voice.

        The request model used to default to OpenAI's "nova"; ElevenLabs does
        not know that id, so every recap read failed on the primary and came
        back in the fallback voice even with credits to spare (prod 2026-09-13).
        """
        from app.api.deps import SynthesizeTTSRequest

        body = SynthesizeTTSRequest(text="Recap time.")
        primary = FakeProvider("elevenlabs", "george-id", audio=b"george-audio")
        backup = FakeProvider("openai", "nova", audio=b"backup-audio")
        service = TTSService(provider=primary, fallback_provider=backup)

        audio = await service.synthesize(body.text, voice=body.voice)

        assert body.voice is None
        assert audio == b"george-audio"
        assert primary.calls == [("Recap time.", "george-id")]
        assert backup.calls == []


class GatedProvider(FakeProvider):
    """Blocks inside `synthesize` until released, so two callers can overlap."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.release = asyncio.Event()

    async def synthesize(self, text: str, voice: str, style=None) -> bytes:
        self.calls.append((text, voice))
        await self.release.wait()
        return self._audio


class TestSingleFlight:
    async def test_concurrent_identical_requests_share_one_synthesis(self):
        """The serve-time prefetch and the client's fetch must not both pay.

        Both land within ~100 ms on every first question; the cache is only
        written after synthesis, so without coalescing each one misses it and
        the provider is billed twice for the same audio (prod 2026-09-13).
        """
        primary = GatedProvider("elevenlabs", "george-id", audio=b"george-audio")
        service = TTSService(provider=primary, fallback_provider=None)

        first = asyncio.create_task(service.synthesize("Question one."))
        second = asyncio.create_task(service.synthesize("Question one."))
        await asyncio.sleep(0)  # let both reach the provider gate
        primary.release.set()

        assert await asyncio.gather(first, second) == [b"george-audio"] * 2
        assert primary.calls == [("Question one.", "george-id")]
        assert service._in_flight == {}

    async def test_a_departing_waiter_does_not_cancel_the_shared_synthesis(self):
        """A client that hangs up mid-read must not kill the other waiter's audio."""
        primary = GatedProvider("elevenlabs", "george-id", audio=b"george-audio")
        service = TTSService(provider=primary, fallback_provider=None)

        leader = asyncio.create_task(service.synthesize("Question one."))
        follower = asyncio.create_task(service.synthesize("Question one."))
        await asyncio.sleep(0)
        leader.cancel()
        primary.release.set()

        assert await follower == b"george-audio"
        assert service.cache.get("Question one.", "george-id") == b"george-audio"
