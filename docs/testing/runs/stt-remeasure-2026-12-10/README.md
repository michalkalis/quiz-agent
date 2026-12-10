# Speech recognition re-measured: OpenAI vs ElevenLabs Scribe (2026-12-10)

Founder ask (2026-12-10): move answer recognition to ElevenLabs if that loses no quality. This run replays the
same 79 founder-labelled recordings as the 2026-12-04 replay through 7 configurations and 3 combined schemes.

**Verdict: no.** No ElevenLabs configuration matches OpenAI on these clips. The best Scribe setups land at
48 to 49 of 79 against OpenAI's 61 of 79. OpenAI wins 16 to 19 of the clips where the two disagree, Scribe wins 3 to 6.
The exact McNemar p is 0.004 to 0.017, so the gap is not noise, even with n = 79. The only gain is the scheme
already live: OpenAI first, then Scribe when OpenAI hears nothing (62/79, +1 clip, about 4 % more cost).

## Corpus and judging (same as 12-04)

- 80 TestFlight answer recordings (16 kHz mono WAV, 5.3 min in total), 79 labelled by the founder with what was actually said:
  62 sk, 11 cs, 6 en; 7 multiple-choice, 72 open. The selection, audio and labels are identical to 12-04.
- Correct means the transcript equals the founder's label after lowercasing and removing punctuation. This is the same rule as 12-04.
  It measures hearing, not the game verdict, and it is strict: "Ôsmou" for a spoken "Osmou" counts as wrong.
- What each engine was given matches production. Every config got the question's language. Multiple-choice clips also got
  keyterms (option texts plus spoken labels, `mcq_keyterms`). Open questions got no keyterms, because production deliberately
  never biases toward the correct answer (`apps/quiz-agent/app/api/routes/voice.py` `mcq_keyterms`). OpenAI also gets the
  question as a prompt. Batch Scribe has no prompt parameter, so only the realtime config got the question (`previous_text`).

## Results (n = 79)

| Config | Correct /79 | Empty | sk /62 | cs /11 | en /6 | Median ms | p90 ms | USD / 1000 answers* | vs OpenAI prod (wins/losses, p) |
|---|---|---|---|---|---|---|---|---|---|
| **oa_prod**: gpt-transcribe, question prompt, unprompted retry on empty (production minus fallback) | **61** | 4 | 47 | 10 | 4 | 562 | 1048 | 0.30 | baseline |
| oa_1204: same, single call (the 12-04 harness) | 59 | 6 | 45 | 10 | 4 | 572 | 903 | 0.30 | 0/2, 0.50 |
| el_1204: scribe_v3, language, MCQ keyterms (as 12-04) | 49 | 0 | 37 | 8 | 4 | 519 | 1005 | 0.22 | 5/17, 0.017 |
| el_v3_tuned: + no_verbatim, temperature 0, raw PCM | 48 | 0 | 39 | 6 | 3 | 468 | 663 | 0.22 | 6/19, 0.015 |
| el_live_ctx: scribe_v3_live realtime, question as previous_text, keyterms | 48 | 1 | 36 | 8 | 4 | 864** | 1179** | 0.25 | 3/16, 0.004 |
| el_v3_autolang: scribe_v3, no language_code | 33 | 1 | 24 | 5 | 4 | 516 | 664 | 0.22 | 2/30, <0.001 |
| el_v2: scribe_v2, language, MCQ keyterms | 37 | 0 | 27 | 7 | 3 | 441 | 767 | 0.22 | 2/26, <0.001 |
| **OpenAI prod, then Scribe on empty** (live today) | **62** | 0 | 48 | 10 | 4 | 562 | 1048 | 0.31 | 1/0, 1.0 |
| Scribe (el_1204), then OpenAI on empty | 49 | 0 | 37 | 8 | 4 | 519 | 1005 | 0.22 | 5/17, 0.017 |
| Scribe, then OpenAI when min word logprob < −0.3 | 59 | 4 | 46 | 9 | 4 | 545 | 1576 | 0.31 | 4/6, 0.75 |

\* Cost counts audio minutes at list prices. OpenAI gpt-transcribe is $0.0045/min; this figure comes from secondary sources and
`docs/research/answer-recognition-vs-wispr-2026-10-14.md` and is not confirmed on openai.com. Scribe v3/v2 batch is $0.20/h,
Scribe v3 Live is $0.22/h, and keyterms add $0.05/h (all from the ElevenLabs pricing page). Clips average 4 s. At these volumes
the cost difference is about 0.08 USD per 1000 answers, which is negligible.
\*\* For realtime, the whole clip was streamed at once, so latency runs from connect to the committed transcript. In the app,
audio streams while the player speaks, so the real wait would be the commit time only: median 470 ms, p90 626 ms.

Notes:
- Scribe never returns empty. It always guesses something, which is why "Scribe first, OpenAI on empty" never calls OpenAI.
- The low-confidence scheme uses Scribe's per-word `logprob` from the response. The −0.3 threshold was tuned on these same
  79 clips, so 59/79 is optimistic, and it still does not reach 61. It also has the worst p90, because uncertain clips pay for two calls.
- Language matters a lot for Scribe: without `language_code`, Slovak drops to 24/62. Scribe v3 beats v2 by 12 clips.
- No variant can test answer-word biasing fairly. Keyterms equal to the correct answer would inflate both engines, and
  production forbids it for open questions.

## Where the best Scribe config (el_1204) and OpenAI disagree (22 clips)

OpenAI right, Scribe wrong (17): 5165da6b, 730534cc, 76ba5f12, 77ccd49f ("Resident Evil" became nonsense), 8eed2b17,
92bc4a1e (expected *Kriket*: the player said it, and Scribe returned an English spelling), ae79bc7d, af7948ed, b13ff37c,
b2196517, b2ca0e96, b7b57c55, c2fd2c93 (expected *Vokáň*: a correct answer lost), e6912e9b, f0ede0e2, f1ae9cf2
(expected *Amen break*: "Amen" became "Áno"), 36a79dec.
Scribe right, OpenAI wrong (5): 014198f6 (OpenAI empty; already rescued by the live fallback), 039b32ce, 6eff5df1,
d2f33b9f, ef0cd76b (OpenAI wrote "Ôsmou", which is the expected answer, so this miss is harmless in the game).
Most of Scribe's misses are Slovak or Czech words turned into a near-neighbour word (Okno → Okná, Záchod → Zákon, Anglicko → Anglická).
These are the cases where OpenAI's question prompt helps, and batch Scribe has no input for it.
What the player said and what each engine heard is player speech. The repo is public, so that text stays out of git, in
`raw/disagreements.txt` in the main checkout (untracked). Clip ids map to `~/.cache/trubbo-voice-samples/<id>*.json`.

## What changed versus 12-04

- The OpenAI baseline reproduces: 61/79 with today's production path. The 12-04 single-call harness gives 59/79 this time.
- Scribe as on 12-04 scored 49/79 (51 on 12-04). Scribe is not deterministic: the docs say `seed` is best effort only.
- New: tuned Scribe (no_verbatim, temperature 0, PCM), Scribe v3 Live with question context, no-language and v2 controls,
  and both combined schemes. None of them close the gap.
- 12-04 sent multiple-choice keyterms to Scribe the same way. Production's empty-fallback sends Scribe no keyterms
  (`_scribe_fallback`). That difference can only affect the 7 multiple-choice clips.

## ElevenLabs options checked (docs, 2026-12-10)

- Batch models: `scribe_v3` (newest, "most accurate … for recorded audio") and `scribe_v2`; `scribe_v1` is deprecated.
  Realtime: `scribe_v3_live` (newest; accepts `previous_text` on the first chunk, plus `keyterms`) and `scribe_v2_realtime`.
  https://elevenlabs.io/docs/overview/models
- Batch parameters: `keyterms` (up to 1000 terms, 50 characters and 5 words each; 20 % surcharge; above 100 terms, a 20 s minimum bill),
  `language_code`, `temperature` 0 to 2, `seed` (best effort), `no_verbatim`, `tag_audio_events`, `diarize`, and
  `file_format` = `pcm_s16le_16` (lower latency). There is no prompt or context input. The response has `language_probability`
  and a per-word `logprob`. https://elevenlabs.io/docs/api-reference/speech-to-text/convert
- Realtime protocol: https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime
- Prices: https://elevenlabs.io/pricing/api. OpenAI model page: https://developers.openai.com/api/docs/models/gpt-transcribe

## Reproduce

`scripts/stt_remeasure.py` (run with `--go` to call the providers, then `--score`). Labels, audio and per-config
transcripts are in `docs/testing/runs/stt-remeasure-2026-12-10/raw/` in the main checkout (untracked; never commit).
Provider spend for this run is about 0.15 USD in total: OpenAI about 11 audio minutes, ElevenLabs about 27 audio minutes.
