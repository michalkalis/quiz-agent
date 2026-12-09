"""Listening check: does the question voice add words after foreign names?

Founder 2026-12-01 (sk): with a foreign or uncommon word or name, the voice
starts it right and then adds a word or two that is not in the text. The
suspect is the 2026-11-18 switch of sk/cs to ``eleven_flash_v2_5`` (chosen
for its speed setting; the 2026-10-25 research had already rejected Flash
for weaker non-English pronunciation).

The script reads the same questions with each candidate model, the way the
server sends them (number normalization, voice, speed, language_code), then
transcribes every clip word for word and lists the words the voice added or
changed. Output: ``<out>/report.md`` + one MP3 per clip, so each finding can
be heard.

Needs ``ELEVENLABS_API_KEY`` and ``OPENAI_API_KEY`` (repo ``.env``). Costs
about 6k ElevenLabs characters per run with the defaults.

    cd apps/quiz-agent
    uv run python scripts/tts_extra_words_check.py                  # built-in sk questions
    uv run python scripts/tts_extra_words_check.py --file q.txt     # one question per line
    uv run python scripts/tts_extra_words_check.py --language cs --runs 2
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import io
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT.parents[1] / ".env")
load_dotenv(ROOT / ".env")

from app.config import get_settings
from app.tts.number_normalization import normalize_numbers_for_tts
from app.tts.providers import ElevenLabsTTSProvider
from app.tts.voices import (
    ELEVENLABS_DEFAULT_VOICE,
    SpeechStyle,
    speech_style,
)
from quiz_shared.llm import factory as llm_factory

# Questions in the shape the corpus has, each with a foreign name or word.
SAMPLES = {
    "sk": [
        "Ktorý nemecký skladateľ napísal operu Tristan a Izolda? Richard Wagner, Johannes Brahms, Robert Schumann alebo Carl Maria von Weber?",
        "V ktorom meste stojí Guggenheimovo múzeum navrhnuté Frankom Gehrym?",
        "Ako sa volal frontman skupiny Queen, ktorý sa narodil na Zanzibare?",
        "Ktorý film režíroval Quentin Tarantino v roku 1994?",
        "Ktorý francúzsky impresionista namaľoval sériu obrazov Lekná v Giverny?",
        "Akú značku áut založil Ferruccio Lamborghini?",
        "Ktorý tenista vyhral Wimbledon osemkrát: Roger Federer, Novak Djokovič alebo Pete Sampras?",
        "V ktorej krajine leží sopka Eyjafjallajökull?",
        "Ktorá speváčka nahrala album Rumours so skupinou Fleetwood Mac?",
        "Ako sa volá hlavný hrdina Tolkienovho Hobita, Bilbo Baggins alebo Frodo Baggins?",
        "Ktorý vedec formuloval princíp neurčitosti, Werner Heisenberg alebo Erwin Schrödinger?",
        "V ktorom meste sídli futbalový klub Borussia Dortmund?",
    ],
    "cs": [
        "Který německý skladatel napsal operu Tristan a Isolda? Richard Wagner, Johannes Brahms, Robert Schumann nebo Carl Maria von Weber?",
        "Ve kterém městě stojí Guggenheimovo muzeum navržené Frankem Gehrym?",
        "Jak se jmenoval frontman skupiny Queen, který se narodil na Zanzibaru?",
        "Který film režíroval Quentin Tarantino v roce 1994?",
        "Ve které zemi leží sopka Eyjafjallajökull?",
        "Který vědec formuloval princip neurčitosti, Werner Heisenberg nebo Erwin Schrödinger?",
    ],
}


def candidates(language: str) -> dict[str, SpeechStyle]:
    """Today's style first, then the models worth comparing against it."""
    live = speech_style(language, get_settings().tts_language_styles) or SpeechStyle()
    speed, voice = live.speed, live.voice
    return {
        "live": live,
        # Same price and API as Flash, same speed + language_code support.
        "turbo_v2_5": SpeechStyle("eleven_turbo_v2_5", speed, language, voice),
        "flash_no_lang": SpeechStyle("eleven_flash_v2_5", speed, None, voice),
        # Before 2026-11-18: no speed (v4 Turbo ignores it).
        "v4_turbo": SpeechStyle("eleven_v4_turbo", None, None, voice),
        # Highest quality, double price; takes speed, not language_code.
        "multilingual_v2": SpeechStyle("eleven_multilingual_v2", speed, None, voice),
    }


_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(text)]


def extra_words(sent: str, heard: str) -> list[str]:
    """Words in the transcript that are not in the text (added or changed)."""
    a, b = words(sent), words(heard)
    found = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(
        a=a, b=b, autojunk=False
    ).get_opcodes():
        if op == "insert":
            found.append("+" + " ".join(b[j1:j2]))
        elif op == "replace" and (j2 - j1) > (i2 - i1):
            found.append(f"{' '.join(a[i1:i2])} → {' '.join(b[j1:j2])}")
    return found


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--language", default="sk", choices=sorted(SAMPLES))
    parser.add_argument("--file", type=Path, help="one question per line")
    parser.add_argument("--models", help="comma list of candidate names (default all)")
    parser.add_argument("--runs", type=int, default=1, help="clips per question+model")
    parser.add_argument("--out", type=Path, default=Path("tts_extra_words_check"))
    args = parser.parse_args()

    lang = args.language
    questions = (
        [line.strip() for line in args.file.read_text().splitlines() if line.strip()]
        if args.file
        else SAMPLES[lang]
    )
    styles = candidates(lang)
    if args.models:
        styles = {k: v for k, v in styles.items() if k in args.models.split(",")}
    args.out.mkdir(parents=True, exist_ok=True)

    tts = ElevenLabsTTSProvider()
    stt = llm_factory.openai_client(async_=True, direct=True)  # audio: OpenAI direct
    sem = asyncio.Semaphore(4)

    async def one(name: str, style: SpeechStyle, qi: int, run: int, text: str):
        sent = normalize_numbers_for_tts(text, lang)
        async with sem:
            audio = await tts.synthesize(
                sent, style.voice or ELEVENLABS_DEFAULT_VOICE, style
            )
            path = args.out / f"{name}_q{qi + 1:02d}_r{run + 1}.mp3"
            path.write_bytes(audio)
            buf = io.BytesIO(audio)
            buf.name = path.name
            heard = (
                await stt.audio.transcriptions.create(
                    model="gpt-4o-transcribe", file=buf, language=lang
                )
            ).text
        return name, qi, path.name, sent, heard, extra_words(sent, heard)

    jobs = [
        one(name, style, qi, run, q)
        for name, style in styles.items()
        for qi, q in enumerate(questions)
        for run in range(args.runs)
    ]
    results = await asyncio.gather(*jobs, return_exceptions=True)

    lines = [f"# TTS extra-words check ({lang})", ""]
    lines.append("| Model | Model id | Clips with extra words |")
    lines.append("|---|---|---|")
    for name, style in styles.items():
        rows = [r for r in results if not isinstance(r, Exception) and r[0] == name]
        bad = sum(1 for r in rows if r[5])
        lines.append(f"| {name} | {style.model or 'default'} | {bad} / {len(rows)} |")
    errors = [r for r in results if isinstance(r, Exception)]
    if errors:
        lines += ["", f"**{len(errors)} clips failed:** {errors[0]!r}"]
    lines += ["", "## Clips with extra words", ""]
    for r in sorted(
        (r for r in results if not isinstance(r, Exception)), key=lambda r: (r[1], r[0])
    ):
        name, qi, fname, sent, heard, extra = r
        if extra:
            lines += [
                f"**Q{qi + 1} · {name}** (`{fname}`): {'; '.join(extra)}",
                f"- text: {sent}",
                f"- heard: {heard}",
                "",
            ]
    report = args.out / "report.md"
    report.write_text("\n".join(lines))
    print("\n".join(lines[: 4 + len(styles)]))
    print(f"\nReport: {report}")


if __name__ == "__main__":
    asyncio.run(main())
