"""Text-to-Speech (TTS) module for quiz audio responses.

Provides voice synthesis for questions and feedback with intelligent caching
to minimize costs. The synthesis backend is ElevenLabs, see `providers.py`.
"""

from .service import TTSService
from .cache import TTSCache
from .providers import TTSProvider, build_provider
from .voices import STATIC_FEEDBACK, ELEVENLABS_VOICES

__all__ = [
    "TTSService",
    "TTSCache",
    "TTSProvider",
    "build_provider",
    "STATIC_FEEDBACK",
    "ELEVENLABS_VOICES",
]
