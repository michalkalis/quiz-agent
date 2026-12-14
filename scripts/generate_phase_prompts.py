#!/usr/bin/env python3
"""Generate the bundled phase prompts in the app voice (#243.3).

Founder 2026-11-24: "Premýšľaj." / "Odpovedaj." and the other short phase
lines play from the app bundle, so they sound at once and without signal, in
the same ElevenLabs voice, model and speed the backend uses for every other
spoken line (`TTSService` with the quiz language's style). Never the iOS
system voice.

The texts live in `PHASE_PROMPTS` below and MUST match
`apps/ios-app/Hangs/Hangs/Utilities/PhasePrompt.swift` (a unit test there
checks that every case has a bundled file per language).

#263.4c (beta 2026-12-14): the first set was made with its own model and
per-prompt voice settings, so it sounded like another voice and level than
the question. Now every prompt is synthesized exactly like question audio:
the language's `TTS_LANGUAGE_STYLES` style (model, voice, language code) and
the backend's `boost_volume`, NO per-prompt overrides (none are needed: no
prompt is pronounced differently from how its text reads).

Loudness: each language's reference is the mean integrated loudness (LUFS,
ffmpeg ebur128) of REF_COUNT question clips made by the same path. Single words
differ in peak-to-loudness ratio, so each prompt gets one plain gain (ffmpeg
`volume`, no limiter or compressor) to land on that reference, and is measured
again. Gains that would clip are reported, never hidden. A table is printed.

Every clip is requested ONCE (raw provider audio is kept in the work dir, so
re-running the loudness step costs nothing). Each clip is transcribed once with
the language given, as a check only (never kept or retried on a miss); a
mismatch or a duration far from the old clip is listed as suspicious.

Usage (repo root; ElevenLabs/OpenAI keys come from the root .env like the app,
or from the main checkout's .env when run in a worktree). Python 3.13 with
audioop-lts (pydub), ffmpeg on PATH:
    cd apps/quiz-agent && uv run --no-sync python ../../scripts/generate_phase_prompts.py --force
    ... --only sk          # one language
    ... --key answer       # one prompt
    ... --force            # overwrite bundled files that already exist
    ... --refresh          # request fresh raw takes (paid; default reuses --work)
    ... --work DIR         # keep raw takes here (default $TMPDIR/phase-prompt-work)
"""

import argparse
import asyncio
import io
import json
import os
import re
import statistics
import subprocess
import sys
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "apps/ios-app/Hangs/Hangs/Resources/PhasePrompts"

# key -> language -> text. Keys are `PhasePrompt.resourceName` on iOS.
PHASE_PROMPTS: dict[str, dict[str, str]] = {
    "think": {
        "sk": "Premýšľaj.",
        "cs": "Přemýšlej.",
        "en": "Think.",
        "uk": "Подумай.",
    },
    "think-5": {
        "sk": "Premýšľaj, máš päť sekúnd.",
        "cs": "Přemýšlej, máš pět sekund.",
        "en": "Think, you have five seconds.",
        "uk": "Подумай, маєш п'ять секунд.",
    },
    "think-10": {
        "sk": "Premýšľaj, máš desať sekúnd.",
        "cs": "Přemýšlej, máš deset sekund.",
        "en": "Think, you have ten seconds.",
        "uk": "Подумай, маєш десять секунд.",
    },
    "think-20": {
        "sk": "Premýšľaj, máš dvadsať sekúnd.",
        "cs": "Přemýšlej, máš dvacet sekund.",
        "en": "Think, you have twenty seconds.",
        "uk": "Подумай, маєш двадцять секунд.",
    },
    "think-30": {
        "sk": "Premýšľaj, máš tridsať sekúnd.",
        "cs": "Přemýšlej, máš třicet sekund.",
        "en": "Think, you have thirty seconds.",
        "uk": "Подумай, маєш тридцять секунд.",
    },
    "answer": {
        "sk": "Odpovedaj.",
        "cs": "Odpovídej.",
        "en": "Answer.",
        "uk": "Відповідай.",
    },
    # The second silence (#243.4, founder 2026-11-24): the offer names the
    # exact command words, the long line the first times a player hears it
    # (iOS counts), the short one after.
    "no-answer-offer": {
        "sk": "Nepočujem odpoveď. Povedz: zopakuj, a prečítam otázku. Povedz: znova, a môžeš odpovedať. Alebo povedz: ďalšia.",
        "cs": "Neslyším odpověď. Řekni: zopakuj, a přečtu otázku. Řekni: znovu, a můžeš odpovědět. Nebo řekni: další.",
        "en": "I can't hear an answer. Say: repeat, and I'll read the question. Say: again, and you can answer. Or say: next.",
        "uk": "Не чую відповіді. Скажи: повтори, і я прочитаю питання. Скажи: ще раз, і зможеш відповісти. Або скажи: пропусти.",
    },
    "no-answer-offer-short": {
        "sk": "Nepočujem odpoveď. Povedz: zopakuj. Znova. Alebo ďalšia.",
        "cs": "Neslyším odpověď. Řekni: zopakuj. Znovu. Nebo další.",
        "en": "I can't hear an answer. Say: repeat. Again. Or next.",
        "uk": "Не чую відповіді. Скажи: повтори. Ще раз. Або пропусти.",
    },
    "say-next": {
        "sk": "Povedz: ďalšia.",
        "cs": "Řekni: další.",
        "en": "Say: next.",
        "uk": "Скажи: пропусти.",
    },
    # #251 (founder 2026-11-30): tips spread over the first quizzes. The
    # command words are the ones on screen (VoiceCommandLexicon).
    "tip-confirm": {
        "sk": "Ak to nesedí, povedz: znova. Inak sa odpoveď o chvíľu potvrdí sama.",
        "cs": "Jestli to nesedí, řekni: znovu. Jinak se odpověď za chvíli potvrdí sama.",
        "en": "If that's not right, say: again. Otherwise your answer is confirmed in a moment.",
        "uk": "Якщо це не так, скажи: ще раз. Інакше відповідь за мить підтвердиться сама.",
    },
    "tip-confirm-short": {
        "sk": "Ak to nesedí, povedz: znova.",
        "cs": "Jestli to nesedí, řekni: znovu.",
        "en": "If that's not right, say: again.",
        "uk": "Якщо це не так, скажи: ще раз.",
    },
    "tip-answer-early": {
        "sk": "Odpovedať môžeš aj skôr. Povedz: odpovedz.",
        "cs": "Odpovědět můžeš i dřív. Řekni: odpověz.",
        "en": "You can answer sooner. Say: answer.",
        "uk": "Відповісти можна й раніше. Скажи: відповідай.",
    },
}

REF_COUNT = 5


def _words(text: str) -> str:
    return re.sub(r"[^\w]+", " ", unicodedata.normalize("NFC", text.lower())).strip()


TOLERANCE_LU = 1.5  # task limit: each prompt within this of the question reference
OLD_DURATION_OUTLIER = 0.40  # new clip length vs the old one: flag beyond +-40 %

# Reference "questions": the first REF_COUNT website sample questions per
# language (apps/website/src/topics/questions.<lang>.json). Ukrainian has no
# sample file, so these are written here. Reference only, never shipped.
UK_REFERENCE_QUESTIONS = [
    "Яка річка протікає через Київ?",
    "Який хімічний елемент має символ Au?",
    "У якому місті розташований Хрещатик?",
    "Скільки хвилин триває футбольний матч без додаткового часу?",
    "Хто написав поему «Кобзар»?",
]


def _load_env() -> None:
    """Root .env like the app; in a worktree fall back to the main checkout's."""
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    common = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if common:
        load_dotenv((REPO_ROOT / common).resolve().parent / ".env")


def reference_questions(language: str) -> list[str]:
    if language == "uk":
        return UK_REFERENCE_QUESTIONS[:REF_COUNT]
    data = json.loads(
        (REPO_ROOT / f"apps/website/src/topics/questions.{language}.json").read_text()
    )
    texts: list[str] = []
    for topic in data.values():  # one per topic: variety, short enough to read
        if topic and len(topic[0]["q"]) < 200:
            texts.append(topic[0]["q"])
    return texts[:REF_COUNT]


def measure(audio: bytes) -> tuple[float, float]:
    """(integrated LUFS, sample peak dBFS) of an mp3, by ffmpeg ebur128."""
    out = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            "pipe:0",
            "-af",
            "ebur128=peak=sample",
            "-f",
            "null",
            "-",
        ],
        input=audio,
        capture_output=True,
        check=True,
    ).stderr.decode()
    summary = out[out.rindex("Summary:") :]
    lufs = float(re.search(r"I:\s+(-?[\d.]+|-inf)\s+LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS", summary).group(1))
    return lufs, peak


def duration(audio: bytes) -> float:
    from pydub import AudioSegment

    return len(AudioSegment.from_file(io.BytesIO(audio), format="mp3")) / 1000


def apply_gain(audio: bytes, gain_db: float) -> bytes:
    """One plain gain, no limiter or compressor, same 64k mp3 as the backend."""
    return subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-af",
            f"volume={gain_db:.2f}dB",
            "-b:a",
            "64k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=audio,
        capture_output=True,
        check=True,
    ).stdout


class Voice:
    """Question-audio synthesis: the backend's own path, one request per clip."""

    def __init__(self, work: Path):
        from app.tts.service import TTSService, boost_volume

        self.service = TTSService(cache_dir=str(work / "tts-cache"))
        self.boost = boost_volume
        self.requests = 0

    async def raw(self, text: str, language: str, path: Path, force: bool) -> bytes:
        if path.exists() and not force:
            return path.read_bytes()
        style = self.service.style_for(language)
        provider = self.service.provider  # the primary only, never the failover
        audio = await provider.synthesize(
            text, self.service._primary_voice(style), style
        )
        self.requests += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        return audio

    def boosted(self, raw: bytes) -> bytes:
        """The backend's `boost_volume`; proves it ran (it fails open on error)."""
        out = self.boost(raw)
        if out == raw:
            raise RuntimeError(
                "boost_volume returned its input: Python 3.13 without audioop-lts?"
            )
        return out


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="one language (sk, cs, en, uk)")
    parser.add_argument("--key", help="one prompt key (e.g. no-answer-offer)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite bundled files that already exist",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="request the raw takes again (paid); default reuses --work",
    )
    parser.add_argument(
        "--work", default=os.environ.get("TMPDIR", "/tmp") + "/phase-prompt-work"
    )
    args = parser.parse_args()
    work = Path(args.work)

    _load_env()
    sys.path.insert(0, str(REPO_ROOT / "apps/quiz-agent"))
    from quiz_shared.llm import factory

    stt = factory.openai_client(direct=True)
    voice = Voice(work)
    if voice.service.provider.name != "elevenlabs":
        print(f"x primary TTS is {voice.service.provider.name}, not ElevenLabs")
        return 1
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    rows, suspicious = [], []
    for language in ("sk", "cs", "en", "uk"):
        if args.only and language != args.only:
            continue
        refs = []
        for i, text in enumerate(reference_questions(language)):
            raw = await voice.raw(
                text, language, work / "ref" / f"{language}-{i}.raw.mp3", args.refresh
            )
            boosted = voice.boosted(raw)
            (work / "ref" / f"{language}-{i}.mp3").write_bytes(boosted)
            refs.append(measure(boosted)[0])
        reference = statistics.mean(refs)
        print(
            f"{language}: question reference {reference:.1f} LUFS "
            f"(clips {', '.join(f'{r:.1f}' for r in refs)})"
        )

        for key, texts in PHASE_PROMPTS.items():
            if args.key and key != args.key:
                continue
            text = texts[language]
            path = OUTPUT_DIR / f"{key}.{language}.mp3"
            old = path.read_bytes() if path.exists() else None
            if old is not None and not args.force:
                continue
            try:
                raw = await voice.raw(
                    text, language, work / "raw" / f"{key}.{language}.mp3", args.refresh
                )
            except Exception as error:  # noqa: BLE001 - report every miss, then fail
                print(f"x {path.name}: {error}")
                return 1
            boosted = voice.boosted(raw)
            before, _ = measure(boosted)
            gain = reference - before
            final = apply_gain(boosted, gain)
            after, after_peak = measure(final)
            heard = stt.audio.transcriptions.create(
                model="gpt-4o-transcribe", file=("take.mp3", final), language=language
            ).text
            new_len, old_len = duration(final), (duration(old) if old else None)
            notes = []
            if _words(heard) != _words(text):
                notes.append(f"heard {heard!r}")
            if old_len and abs(new_len / old_len - 1) > OLD_DURATION_OUTLIER:
                notes.append(f"length {new_len:.1f}s vs old {old_len:.1f}s")
            if abs(after - reference) > TOLERANCE_LU:
                notes.append(f"{after - reference:+.1f} LU off")
            if notes:
                suspicious.append(f"{path.name}: " + "; ".join(notes))
            if old is not None:
                old_dir = work / "old"
                old_dir.mkdir(parents=True, exist_ok=True)
                (old_dir / path.name).write_bytes(old)
            path.write_bytes(final)
            old_lufs = measure(old)[0] if old else float("nan")
            rows.append(
                (language, key, old_lufs, before, gain, after, after_peak, new_len)
            )

    print(
        f"\n{'lang':4} {'prompt':22} {'old':>6} {'raw+boost':>9} {'gain':>6} {'final':>6} {'peak':>6} {'sec':>5}  (LUFS)"
    )
    for language, key, old_l, before, gain, after, peak, seconds in rows:
        print(
            f"{language:4} {key:22} {old_l:6.1f} {before:9.1f} {gain:+6.1f} {after:6.1f} {peak:6.1f} {seconds:5.1f}"
        )
    print(f"\nElevenLabs requests: {voice.requests}; clips written: {len(rows)}")
    print("Suspicious:" if suspicious else "Suspicious: none")
    for line in suspicious:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
