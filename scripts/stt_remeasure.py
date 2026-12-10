"""Offline re-measurement of answer recognition: OpenAI vs ElevenLabs Scribe.

Replays the founder-labelled answer recordings (2026-12-04 set) through several
recogniser configurations and scores each transcript against the founder's
label with the 12-04 rule (lowercase, punctuation stripped, exact match).

Player audio, labels and transcripts are player data: they stay outside git
(pass their folders as arguments). Keys come from the repo-root .env.

    uv run --no-sync python -I scripts/stt_remeasure.py \
        --audio ~/.cache/trubbo-stt-labelling/audio \
        --meta ~/.cache/trubbo-voice-samples \
        --labels <labels.txt> --out <run-dir> --configs oa_1204,el_1204 --go
    uv run --no-sync python -I scripts/stt_remeasure.py --out <run-dir> --score
"""

import argparse
import asyncio
import base64
import io
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from statistics import median

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R / "apps/quiz-agent"), str(R / "packages/shared")]
os.environ.setdefault("STT_EMPTY_FALLBACK_ENABLED", "false")  # isolate engines

from dotenv import load_dotenv

load_dotenv(Path("/Users/agent/code/quiz-agent/.env"))
load_dotenv(R / ".env")

import httpx
import websockets
from app.evaluation.mcq_matcher import label_keyterms, option_labels
from app.voice.transcriber import VoiceTranscriber, sanitize_keyterms

SCRIBE_URL = "https://api.elevenlabs.io/v1/speech-to-text"
LIVE_URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
# USD per audio minute. OpenAI: secondary sources + repo research doc (0.0045).
# ElevenLabs: elevenlabs.io/pricing/api, 0.20 $/h batch, 0.22 $/h live,
# +0.05 $/h when keyterms are sent.
PRICE = {"oa": 0.0045, "el": 0.20 / 60, "live": 0.22 / 60, "kt": 0.05 / 60}


def norm(s):
    return re.sub(r"[^\w ]", "", (s or "").lower()).strip()


def load_clips(a):
    labels = {
        line.split("|", 1)[0]: line.split("|", 1)[1].strip()
        for line in Path(a.labels).read_text(encoding="utf-8").splitlines()
        if "|" in line
    }
    clips = []
    for wav in sorted(Path(a.audio).expanduser().glob("*.wav")):
        meta = json.loads((Path(a.meta).expanduser() / f"{wav.stem}.json").read_text())
        opts = meta.get("options") or None
        kt = (
            [str(v) for v in opts.values()]
            + label_keyterms(option_labels(opts), meta["language"])
            if opts
            else []
        )
        clips.append(
            {
                "id": wav.stem,
                "wav": wav,
                "lang": meta["language"],
                "q": meta["questionText"],
                "kt": sanitize_keyterms(kt),
                "dur": int(meta["durationMs"]) / 1000,
                "label": labels.get(wav.stem[:8]),
            }
        )
    return clips


async def oa(c, tr, retry):
    wav = c["wav"].read_bytes()
    if retry:  # production path: question prompt, unprompted retry on empty
        r = await tr.transcribe_with_quiz_context(
            io.BytesIO(wav),
            c["wav"].name,
            current_question=c["q"],
            language=c["lang"],
            keyterms=c["kt"] or None,
        )
    else:  # 12-04 harness: one primed call
        r = await tr._transcribe_openai(
            io.BytesIO(wav), c["wav"].name, tr.quiz_prompt(c["q"]), c["lang"], c["kt"]
        )
    return {"text": r.text}


async def scribe(c, http, model="scribe_v3", lang=True, kt=True, tuned=False):
    wav = c["wav"].read_bytes()
    data = {"model_id": model, "tag_audio_events": "false"}
    if lang:
        data["language_code"] = c["lang"]
    if kt and c["kt"]:
        data["keyterms"] = c["kt"]
    if tuned:  # verbatim off, greedy, raw PCM (docs: lower latency)
        data.update(
            {"no_verbatim": "true", "temperature": "0", "file_format": "pcm_s16le_16"}
        )
        wav = wav[44:]
    r = await http.post(
        SCRIBE_URL,
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
        data=data,
        files={"file": (c["wav"].name, wav)},
        timeout=60,
    )
    if r.status_code != 200:
        return {"text": "", "error": f"{r.status_code} {r.text[:120]}"}
    j = r.json()
    lps = [
        w["logprob"]
        for w in j.get("words") or []
        if w.get("type") == "word" and w.get("logprob") is not None
    ]
    return {
        "text": (j.get("text") or "").strip(),
        "logprob": min(lps) if lps else None,
        "kt": bool(kt and c["kt"]),
    }


async def live(c, prompt):
    pcm = c["wav"].read_bytes()[44:]
    q = {
        "model_id": "scribe_v3_live",
        "language_code": c["lang"],
        "audio_format": "pcm_16000",
        "commit_strategy": "manual",
    }
    url = LIVE_URL + "?" + "&".join(f"{k}={v}" for k, v in q.items())
    url += "".join(
        f"&keyterms={httpx.URL('', params={'k': k}).query.decode()[2:]}"
        for k in c["kt"]
    )
    async with websockets.connect(
        url, additional_headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}
    ) as ws:
        step = 32000  # 1 s of audio per chunk
        for i in range(0, len(pcm), step):
            m = {
                "message_type": "input_audio_chunk",
                "audio_base_64": base64.b64encode(pcm[i : i + step]).decode(),
                "commit": i + step >= len(pcm),
                "sample_rate": 16000,
            }
            if i == 0 and prompt:
                m["previous_text"] = prompt
            await ws.send(json.dumps(m))
        t0 = time.monotonic()
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), 30))
            mt = m.get("message_type")
            if mt == "committed_transcript":
                return {
                    "text": (m.get("text") or "").strip(),
                    "commit_ms": int((time.monotonic() - t0) * 1000),
                }
            if mt not in ("session_started", "partial_transcript", "warning"):
                return {"text": "", "error": json.dumps(m)[:160]}


def runner(name, tr, http):
    return {
        "oa_1204": lambda c: oa(c, tr, False),
        "oa_prod": lambda c: oa(c, tr, True),
        "el_1204": lambda c: scribe(c, http),
        "el_v3_tuned": lambda c: scribe(c, http, tuned=True),
        "el_v3_autolang": lambda c: scribe(c, http, lang=False),
        "el_v2": lambda c: scribe(c, http, model="scribe_v2"),
        "el_live_ctx": lambda c: live(c, VoiceTranscriber.quiz_prompt(c["q"])),
    }[name]


async def run(a):
    clips = load_clips(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    audio_min = sum(c["dur"] for c in clips) / 60
    print(
        f"clips {len(clips)} labelled {sum(1 for c in clips if c['label'])} audio_min {audio_min:.1f}"
    )
    if not a.go:
        return
    tr = VoiceTranscriber()
    sem = asyncio.Semaphore(4)
    async with httpx.AsyncClient() as http:
        for name in a.configs.split(","):
            fn = runner(name, tr, http)

            async def one(c, fn=fn):
                async with sem:
                    t0 = time.monotonic()
                    try:
                        r = await fn(c)
                    except Exception as e:  # noqa: BLE001 — recorded per clip, counted as empty
                        r = {"text": "", "error": type(e).__name__}
                    r["ms"] = int((time.monotonic() - t0) * 1000)
                    return c["id"], r

            res = dict(await asyncio.gather(*(one(c) for c in clips)))
            (out / f"{name}.json").write_text(
                json.dumps(res, ensure_ascii=False, indent=1)
            )
            errs = sum(1 for r in res.values() if r.get("error"))
            print(name, "done, errors", errs)


def p90(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, math.ceil(0.9 * len(xs)) - 1)]


def mcnemar(b, c):  # exact two-sided binomial on discordant pairs
    n, k = b + c, min(b, c)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)


def score(a):
    out = Path(a.out)
    clips = [c for c in load_clips(a) if c["label"]]
    res = {
        p.stem: json.loads(p.read_text())
        for p in sorted(out.glob("*.json"))
        if p.stem != "score"
    }

    def combo(first, second, use=lambda r: not r["text"]):
        d = {}
        for c in clips:
            r1 = res[first][c["id"]]
            if use(r1):
                r2 = res[second][c["id"]]
                d[c["id"]] = {
                    "text": r2["text"],
                    "ms": r1["ms"] + r2["ms"],
                    "both": True,
                }
            else:
                d[c["id"]] = {**r1, "both": False}
        return d

    if "oa_prod" in res and "el_1204" in res:
        res["oa_prod+el_on_empty"] = combo("oa_prod", "el_1204")
    best_el = a.best or "el_v3_tuned"
    if "oa_prod" in res and best_el in res:
        res[f"{best_el}+oa_on_empty"] = combo(best_el, "oa_prod")
        res[f"{best_el}+oa_on_lowconf"] = combo(
            best_el,
            "oa_prod",
            lambda r: (
                not r["text"] or (r.get("logprob") is not None and r["logprob"] < a.lp)
            ),
        )
    ok = {
        n: {c["id"]: norm(r[c["id"]]["text"]) == norm(c["label"]) for c in clips}
        for n, r in res.items()
    }
    rows = {}
    for n, r in res.items():
        ms = [r[c["id"]]["ms"] for c in clips]
        dur = {c["id"]: c["dur"] / 60 for c in clips}
        cost = 0.0
        for c in clips:
            x = r[c["id"]]
            for part in (
                ["oa", "el"] if x.get("both") else [n.split("_")[0].split("+")[0]]
            ):
                eng = "live" if "live" in n and part == "el" else part
                cost += dur[c["id"]] * PRICE[eng] + (
                    dur[c["id"]] * PRICE["kt"] if part == "el" and c["kt"] else 0
                )
        rows[n] = {
            "correct": sum(ok[n].values()),
            "empty": sum(1 for c in clips if not r[c["id"]]["text"]),
            "by_lang": {
                lg: f"{sum(ok[n][c['id']] for c in clips if c['lang'] == lg)}/{sum(1 for c in clips if c['lang'] == lg)}"
                for lg in ("sk", "cs", "en")
            },
            "median_ms": median(ms),
            "p90_ms": p90(ms),
            "usd_per_1000": round(cost / len(clips) * 1000, 3),
        }
        if "oa_prod" in ok and n != "oa_prod":
            b = sum(1 for i in ok[n] if ok[n][i] and not ok["oa_prod"][i])
            w = sum(1 for i in ok[n] if not ok[n][i] and ok["oa_prod"][i])
            rows[n]["vs_oa_prod"] = {
                "wins": b,
                "losses": w,
                "mcnemar_p": round(mcnemar(b, w), 3),
            }
    (out / "score.json").write_text(json.dumps(rows, indent=1))
    for n, x in rows.items():
        print(n, json.dumps(x))
    if a.diff:
        x, y = a.diff.split(",")
        for c in clips:
            if ok[x][c["id"]] != ok[y][c["id"]]:
                print(
                    c["id"][:8],
                    c["lang"],
                    "| said:",
                    c["label"],
                    "|",
                    x,
                    ":",
                    res[x][c["id"]]["text"],
                    "|",
                    y,
                    ":",
                    res[y][c["id"]]["text"],
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--audio", default="~/.cache/trubbo-stt-labelling/audio")
    p.add_argument("--meta", default="~/.cache/trubbo-voice-samples")
    p.add_argument("--labels", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--configs", default="oa_1204,oa_prod,el_1204,el_v3_tuned")
    p.add_argument("--go", action="store_true")
    p.add_argument("--score", action="store_true")
    p.add_argument("--best")
    p.add_argument("--lp", type=float, default=-1.0)
    p.add_argument("--diff")
    a = p.parse_args()
    score(a) if a.score else asyncio.run(run(a))
