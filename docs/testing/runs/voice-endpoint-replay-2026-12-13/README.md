# #262 — real beta recordings through the end-of-answer detector (2026-12-13)

First step of voice self-testing: 252 consented TestFlight answer recordings (cache `~/.cache/trubbo-voice-samples/`, not in git; **not refreshed from the server** — no admin key in this session, so the corpus is the local cache as of 2026-12-13) replayed through the real `SilenceDetectionService` on a test clock (20 ms buffers, iPhone 17e simulator, iOS 27.0). Aggregates only; per-clip results stay in `~/.cache/trubbo-voice-samples/replay/` (privacy: public repo).

## Run it

```
export TEST_RUNNER_TRUBBO_VOICE_SAMPLES_DIR=~/.cache/trubbo-voice-samples
export TEST_RUNNER_TRUBBO_VOICE_REPLAY_OUT=~/.cache/trubbo-voice-samples/replay   # private
cd apps/ios-app/Hangs && xcodebuild test -scheme Hangs-Local -destination 'platform=iOS Simulator,name=iPhone 17e,OS=27.0' -parallel-testing-enabled NO -only-testing:HangsTests/RealRecordingReplayTests
python3 scripts/voice_endpoint_aggregate.py ~/.cache/trubbo-voice-samples/replay/results.json
```
Without the variable the test is skipped ("skipped: no recordings folder"), so CI is unaffected. About 20 minutes for 252 clips x 3 detector runs.

## Variants
- **old** = energy detector with the steady-noise rule disabled (pre-#1215 behaviour, via a tuning override).
- **now** = energy detector as on main (steady-noise release).
- **+ 5 s limit** = "now" plus the 5 s limit after first speech, applied offline (it lives in `QuizTimersController`, outside the detector): stop = min(detector stop, replay first speech + 5 s).
- **neural** = bundled Silero model.

## Results (stop vs. clip end; delta = detector stop minus sidecar last-word time)

| group | variant | stops before clip end | never stops | premature (> 300 ms before sidecar last word) |
|---|---|---|---|---|
| all 252 | old | 127 | 125 | 12 |
| | now | 134 | 118 | 16 |
| | now + 5 s limit | 150 | 102 | 22 |
| | neural | 140 | 112 | 14 |
| clips that hit the cap on device (>= 7.5 s, 38) | old | 12 | 26 | 5 |
| | now | 19 | 19 | 9 |
| | now + 5 s limit | 31 | 7 | 14 |
| | neural | 16 | 22 | 5 |
| clips the app ended itself (< 7.5 s, 214) | old | 115 | 99 | 7 |
| | now | 115 | 99 | 7 |
| | now + 5 s limit | 119 | 95 | 8 |
| | neural | 124 | 90 | 9 |
| car Bluetooth (72) | old / now / neural | 37 / 39 / 42 | 35 / 33 / 30 | 5 / 5 / 2 |
| other routes (180) | old / now / neural | 90 / 95 / 98 | 90 / 85 / 82 | 7 / 11 / 12 |
| voice processing on (182) | old / now / neural | 93 / 98 / 102 | 89 / 84 / 80 | 7 / 11 / 13 |
| voice processing off (70) | old / now / neural | 34 / 36 / 38 | 36 / 34 / 32 | 5 / 5 / 1 |

Median / p90 of (stop minus last word), all clips: old 695 / 820 ms, now 680 / 820 ms, neural 760 / 840 ms. On device the app waited a median 900 ms (p90 900) after the last word.

Sanity (replay first speech vs on-device `firstSpeechMs`, energy, old rule): 175 clips with both, median difference 60 ms, p90 600 ms, 77% within 200 ms. The replay hears speech in 221 clips, the device reported it in 183 (older builds and neural-detector clips lack the field). Good agreement for most clips, but not exact: the replay is not a bit-exact copy of the on-device signal path (raw WAV vs. live tap).

## Caveats
- Each clip ends where the app stopped recording, so "never stops" (~50%) mostly means "the detector had nothing left to decide within the clip", not "would run to the cap". Only the 38 clips that hit the old cap say anything about the cap.
- For capped clips the sidecar last-word time is where the OLD detector still heard "speech" (noise), so "premature" there (9 of 38 for now) mostly means the new logic stopped where the old one kept listening; that is the intended effect, not cut-off answers. The honest cut-off signal is the "ended itself" group.
- Premature stops are measured against the old detector's own last-word time, not against a human label.
- Small sample; few car clips with cap-length noise.

## Verdict
- **#1215 helps where it matters:** of the 38 clips that ran to the old cap, the steady-noise rule alone ends 7 more (12 to 19 stop), the 5 s limit brings that to 31 of 38; 7 still run to the clip end under the new logic.
- **It does not cut normal answers:** on the 214 clips the app ended itself, the steady-noise rule changes nothing (7 premature before and after); the 5 s limit adds 1. The 7 baseline "premature" are the detector disagreeing with its own on-device record and are worth a listen (ids in the private results).
- **Neural is not clearly better:** similar stop shares, ~70 ms later median stop, fewer premature stops on the car Bluetooth route (2 vs 5) and with voice processing off (1 vs 5), more on the other routes (12 vs 11). On the capped clips it ends fewer (16) than the steady-noise rule (19); the 5 s limit is the bigger lever.
- Next to replay voice commands and answer transcription: the uploaded samples are answer recordings only (to be confirmed), so commands would need their own recording hook plus labels; transcription replay already exists in `scripts/voice_replay.py` (needs the admin key and STT credentials) and could consume the same folder.
