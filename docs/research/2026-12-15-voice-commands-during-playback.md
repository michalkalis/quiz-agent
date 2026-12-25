# Voice commands while the app is reading (barge-in) without call mode: research 2026-12-15

**Trigger:** step 263.8 of [#263 — beta feedback 2026-12-14](../issues/issue-263-beta-feedback-2026-12-14.md) ("again" during the answer, "answer" during the question). **Related:** [bt-route-noise-suppression-2026-09-24](bt-route-noise-suppression-2026-09-24.md) (why voice processing and A2DP cannot coexist), `Utilities/VoiceProcessingPolicy.swift`, `Services/AudioService+MicCapture.swift`, `Services/SilenceDetectionService*.swift`.

## Summary

1. **Every shipping product that hears commands over its own voice either owns the speaker signal (head unit, Alexa Auto loopback), has a dedicated mic array that cancels "unreferenced" sound (Spotify Car Thing, Echo Auto), or runs in phone-call mode (Apple voice processing, WebRTC apps).** A phone app that plays to car A2DP has none of these out of the box. No iOS 26/27 API changes that (none found).
2. **Our advantage:** we know the exact audio and text we are playing. That allows a reference-based echo canceller and a text filter, both independent of the iOS route.
3. **Rank 1: echo-aware command filter on the raw mic** (keep listening during playback, drop recognised words that match what the app is saying at that moment, require the mic level to exceed the level the playback alone would cause). Cheap, on device, no route change. Quality is bounded by how loud the player is versus the car speakers: unmeasured.
4. **Rank 2: software echo cancellation with our own TTS as the reference** (WebRTC AEC3 or SpeexDSP) in front of rank 1. Biggest quality gain, highest risk (Bluetooth delay 150–260 ms that drifts, car DSP non-linearity, C++ build). Prove it offline on recordings before writing app code.
5. **Rank 3: steering-wheel buttons (MPRemoteCommandCenter) as a deterministic complement**, not a replacement. Needs a product decision (becoming the Now Playing app interrupts the player's music). Quick win alongside all three: allow barge-in today on routes where voice processing is already armed (iPhone speaker, Call Mode).

## Comparison

| # | Approach | Works on A2DP / CarPlay without call mode | Expected quality, noisy cabin with speaker echo | Effort / cost (solo) | Cheap pre-check on recordings |
|---|---|---|---|---|---|
| A | Apple voice processing (VPIO, `.voiceChat`) | **No**: switches to chat mode → HFP or iPhone speaker | Good (Apple AEC + NS) | Already built | n/a, rejected by founder |
| B | `setPrefersEchoCancelledInput` (iOS 18.2) | **No**: built-in speaker only | n/a for car | Already built (#204.4) | n/a |
| C | Barge-in only where VP is already armed (iPhone speaker, Call Mode) | Yes (no new route change; car A2DP excluded) | Good on those routes | Low | Desk test, iPhone speaker |
| D | **Echo-aware text + level filter on the raw mic** | **Yes** | Fair to good when the player is as loud as the speakers; fails when the car is much louder (unmeasured) | Low; on device, no dependency | Yes: run the transcriber offline on car recordings |
| E | **Software AEC with our TTS as reference** (AEC3 / SpeexDSP) | **Yes** (pure software on the mic tap) | Potentially good (15–30 dB echo reduction typical for linear AEC; car not measured); breaks if delay is misestimated | Medium-high; C++ dependency, delay alignment | Yes: offline AEC on the same recordings |
| F | Playback-robust keyword spotter (Porcupine, custom KWS with implicit AEC) | Yes | Good in papers when the reference is fed in; vendor engines lack sk/cs/uk (unverified) | High (training) or license + language gap | Partly |
| G | Listening gaps / ducking own voice | Yes | Good inside gaps; not true barge-in | Low | UX test only |
| H | Steering-wheel / remote buttons (MPRemoteCommandCenter) | A2DP: likely yes (AVRCP); CarPlay: buttons reported to remap to call control while the mic runs | Deterministic, noise-proof | Low-medium; Now Playing conflicts with `.mixWithOthers` | In-car log of which commands arrive |
| I | Cloud STT with agent-text echo suppression (Soniox v6) | Yes | Vendor claims strong | Ongoing per-minute cost; contradicts "commands on device, no server" (founder 11-22) | n/a |
| J | Multi-mic "unreferenced" interference cancellation (Car Thing, Echo Auto) | Hardware only | Good (shipping products) | Not possible on iPhone | n/a |

## A–C. What Apple offers, and why it does not cover the car

- **Voice processing (VPIO)** puts the session in `.voiceChat`; chat modes only allow duplex call routes, so A2DP drops out (documented, see the 09-24 research). On car Bluetooth this means HFP: call audio quality, "call" on the display, call volume. Founder rejected it (#263 point 4).
- **`setPrefersEchoCancelledInput(_:)`** (iOS 18.2) is, per Apple's docs, for "audio playing out of the **built-in speaker**", valid only in `.playAndRecord` + `.default`, on "certain 2024 or later iPhone models"; the enabled state "may change if the audio route changes to one that doesn't support echo cancellation" [1]. **Verified: it does not help a car speaker.**
- **CarPlay:** a developer reports that once an app's mic runs continuously, CarPlay moves the steering-wheel transport buttons from media to call control, with no opt-out API [2]. A second thread asks whether the **car's** mic can be captured without communications mode; a search summary attributes "no supported AVAudioSession configuration or CarPlay API" to an Apple responder [3] (**unverified**: forum pages were blocked to our fetcher). An open-source assistant app (Oct 2026) found that recording through the CarPlay car mic made other apps' music play from the left speaker only, and switched wake listening to the iPhone's built-in mic [4]. Our app already pins the built-in mic (#204.5), which is the right base.
- **CarPlay "voice-based conversation" entitlement** (iOS 26.4) is for apps that "provide access to a generative model or similar services"; the apps may hold an audio session only while voice is in active use [5][6]. It adds templates, not echo cancellation. Whether a quiz qualifies is **unverified**.
- **iOS 27:** no new public echo-cancellation or Bluetooth voice-processing API found; one WebKit bug reports crackling with voice-processing capture on iOS 27 [7]. **Unverified that nothing changed** (no release notes read).
- **C, quick win:** the app already arms VP on the iPhone speaker and in Call Mode (`VoiceProcessingPolicy.voiceProcessingSafeOutputs`). On those routes the mic input is already echo-cancelled, so commands during reading can be enabled there with no new audio tech. It does not solve the car-stereo case the founder cares about most.

## D. Echo-aware command filter on the raw mic (rank 1)

**How:** keep the command listener running (no VP) while the app speaks. Treat a recognised command as real only if (1) the word is **not** what the app is saying at that moment: compare against the TTS text near the current playback position, using ElevenLabs character timestamps (`/with-timestamps` returns `character_start_times_seconds` [8]) or a position estimate from the local player; and (2) the mic level exceeds what the playback alone would produce (an envelope of our own TTS samples, delayed by the measured route latency, gives the expected echo level; only a clear excess counts as the player talking).
**Who:** Deepgram's barge-in guide recommends exactly "compare the STT output against the TTS text the agent just spoke" as the software-only fix, plus requiring ≥ 2 words in an interim result [9]. A Nov 2026 engineering write-up layers transcript matching (difflib, 0.80) over minimum speech duration and warns that text alone misjudged 1 of 5 turns (caller repeated the agent's words), so it pairs text with timing [10]. Pipecat and LiveKit expose min-words / min-duration gates for the same reason [11][12]. Soniox v6 (Nov 2026) productised the idea inside the recogniser: the agent's text is streamed alongside audio so its own voice is suppressed [13]. Google holds a "textual echo cancellation" patent [14].
**Car A2DP / CarPlay:** works; nothing changes in the session.
**Quality:** the open question is overlap. When the player speaks *over* the app, the on-device transcriber hears two voices; whether DictationTranscriber still yields the command word at the speech-to-echo ratios of a real cabin is **unmeasured**. Single-word commands are harder than sentences (Deepgram's 2-word rule does not apply to us). Two traps specific to us: command words inside the question or answer text ("again", "znova", "answer"), and phase prompts that say the command word aloud; the time window handles both if the alignment is right.
**Cost:** low; reuses the existing listener and level meter. Main work is the alignment and thresholds.

## E. Software AEC with our own TTS as the reference (rank 2)

**How:** feed the exact PCM we hand to the player as the "far end" and the raw mic as the "near end" into an adaptive echo canceller (WebRTC AEC3 or SpeexDSP), then run D on the output.
**Who:** this is what every smart speaker and the Alexa Auto SDK do when they own the output: Alexa Auto's loopback detector captures the speaker output to stop Alexa waking itself [15]; Microsoft's speech SDK requires a loopback channel for AEC [16]. Keyword-spotting papers feed the playback reference into the model or an adaptive filter (Meta-AF for KWS, ICASSP 2024; iPhonMatchNet; Amazon "implicit AEC") [17][18][19].
**Why it is hard on A2DP:** the delay between our samples and the sound in the cabin is the Bluetooth latency. iOS `outputLatency` understates it; developers measured ~160 ms reported vs 215–220 ms real on AirPods, and drift from 193 to 260 ms within a minute [20][21]. A linear filter only covers tens of ms, so a delay estimate is mandatory: in the Nov 2026 lab, an NLMS canceller failed at 120 ms delay and held after a cross-correlation delay estimate [10]. AEC3 has its own delay estimator and can take an external one [22]; its maximum supported delay is **unverified**. Car head units also apply EQ and loudness processing (non-linear for the canceller), and other apps' music has no reference at all (Spotify had exactly this problem and needed an unreferenced canceller [23]).
**Integration:** no maintained Swift package found; options are the PulseAudio-packaged `webrtc-audio-processing` (meson, Linux-tested only) [24], a Kotlin/Native AEC3 binding with iOS targets [25], or SpeexDSP (small C library). **Unverified** which builds cleanly for iOS arm64.
**Cost:** medium-high one-time engineering, no per-use cost, some CPU on the realtime mic path.

## F. Playback-robust keyword spotting

**How:** a small model trained on the command words with playback mixed in, optionally fed the reference. **Who:** research above [17][18][19]; augmentation with playback is an established recipe [26]. Porcupine claims robustness to background music but treats echo cancellation as a separate front-end step [27][28]. Its language list does not show sk/cs/uk (17 languages, others "case by case") [29]. **Verdict:** a training project with four languages; only worth it if D+E fall short and the recognizer itself is the bottleneck.

## G. Listening gaps and self-ducking

**How:** split reading into parts with ~0.5–0.8 s mic-open gaps (between question and options, between sentences), or drop our own TTS volume by 10–15 dB the moment the level check in D suspects the player is talking, then restore if no command follows. **Who:** the "echo guard" pattern in voice-agent stacks drops mic audio around playback instead [30]; Pipecat's mute strategies are the half-duplex extreme [11]. Self-ducking on suspicion is our idea, not a cited product pattern. **Quality:** gaps are reliable but are not barge-in; self-ducking raises the speech-to-echo ratio exactly when it matters and pairs naturally with D.

## H. Steering-wheel and remote buttons (rank 3, complement)

**How:** register `MPRemoteCommandCenter` handlers (play/pause = answer, next = skip, previous = again) and publish Now Playing info. On A2DP the car's buttons arrive via AVRCP; Apple's CarPlay audio guide routes them through the same command center [31]. **Who:** every podcast and audiobook app. **Blockers:** the app uses `.mixWithOthers`; developer reports say a mixable session cannot be the Now Playing app (**unverified** against current docs) [32]; becoming non-mixable would stop the player's music during a quiz, a product decision. On CarPlay, buttons are reported to switch to call control while the mic runs [2]. **Quality:** deterministic, immune to noise and echo; not voice.

## I–J. Not a fit

- **Cloud recognition with agent-text echo suppression** (Soniox v6 `stt-rt-v6`, text sent 0.5–1 s before playback [13]): strong evidence the text-context idea works, but it streams every second of the quiz to a server and contradicts the founder's "commands instant, on device" decision.
- **Mic arrays with unreferenced cancellation:** Spotify Car Thing used DSP Concepts' Adaptive Interference Canceller because "the Car Thing doesn't know exactly the music that's being played" [23][33]; Echo Auto uses 8 far-field mics, while its audio plays through the phone to the car [34]. iPhone apps cannot run a custom beamformer on the raw mic array.
- **Voice agents (LiveKit, Pipecat, OpenAI Realtime, ElevenLabs Agents):** all rely on platform AEC on the client (WebRTC or Apple voice processing), i.e. call mode on iOS [10][35][36]. LiveKit's adaptive interruption model only separates backchannels from barge-ins after echo is removed [12].

## What to test first on recordings (before any app code)

1. **Record 3 car drives' worth of material with the existing sample sidecars:** A2DP (and CarPlay if available), usual mount and volume, VP off, raw mic at 48 kHz, plus the exact TTS file played and the host time playback started. Script: founder says each command at the start, middle and end of the app's sentences (sk + en at least), at normal voice; 20+ questions with no command (false-trigger base); one run with music from another app; one from the back seat.
2. **Measure the route delay and drift** by cross-correlating the TTS file with the mic (per question). If it drifts more than ~20 ms within a question, E needs a continuous delay tracker.
3. **Baseline D offline on the Mac:** run `SpeechAnalyzer` + `DictationTranscriber` (macOS 26) on the raw recordings in each language; count commands caught, TTS words transcribed, and commands that would be accepted wrongly after the text + time filter. Success bar to propose: ≥ 90 % commands caught, ≤ 1 false command per 50 questions.
4. **Run AEC offline** on the same files (SpeexDSP or AEC3 through a Python binding) with the TTS as reference; measure echo reduction (ERLE) and rerun step 3 on the output. Large gain → build E; small gain → ship D alone or drop barge-in on car A2DP.
5. **Level check:** compute the speech-to-echo ratio at the phone mic (player voice vs car speaker at the usual volume). Below about −10 dB, expect D alone to fail and G's self-ducking to be required.
6. **Buttons (H), 10 minutes in the car:** log which remote commands arrive on A2DP and CarPlay with the current session, then with `.mixWithOthers` removed.

## Unverified / open

- CarPlay car-mic capture without communications mode: Apple reply known only from a search summary [3].
- Whether a mixable session can receive remote commands on iOS 26 [32].
- AEC3 maximum delay; iOS build of AEC3/SpeexDSP; DictationTranscriber accuracy on overlapped speech; real cabin speech-to-echo ratios.
- No iOS 27 release notes read; "no new API" rests on searches only.

## Sources

1. Apple, `setPrefersEchoCancelledInput(_:)`: https://developer.apple.com/documentation/avfaudio/avaudiosession/setprefersechocancelledinput(_:)
2. Apple Forums, CarPlay HID transport buttons remap to call-control during continuous mic capture: https://developer.apple.com/forums/thread/825736
3. Apple Forums, CarPlay vehicle mic capture without communications mode: https://developer.apple.com/forums/thread/839130
4. hermes-conduit PR #316, wake listening on CarPlay via iPhone mic (2026-10-02): https://github.com/kaishi00/hermes-conduit/pull/316
5. Apple, CarPlay voice-based conversation: https://developer.apple.com/documentation/carplay/voice-based-conversation
6. 9to5Mac, iOS 26.4 adds voice-based AI apps to CarPlay (2026-02-18): https://9to5mac.com/2026/02/18/ios-26-4-adds-support-for-voice-based-ai-apps-to-carplay/
7. WebKit bug 326286, iOS 27 crackle with echo-cancelled capture: https://bugs.webkit.org/show_bug.cgi?id=326286
8. ElevenLabs, TTS with timestamps: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
9. Deepgram, Audio preprocessing and barge-in: https://developers.deepgram.com/guides/deep-dives/audio-preprocessing-barge-in
10. Future AGI, Voice agent echo and self-interruption (2026-11-23): https://futureagi.com/blog/voice-agent-echo-self-interruption/
11. Pipecat, Interruptions: https://docs.pipecat.ai/pipecat/fundamentals/interruptions
12. LiveKit, Adaptive interruption handling: https://docs.livekit.io/agents/logic/turns/adaptive-interruption-handling/ and https://livekit.com/blog/adaptive-interruption-handling
13. Soniox STT v6 (2026-11-03): https://soniox.com/blog/soniox-stt-v6 ; MarkTechPost: https://www.marktechpost.com/2026/11/03/soniox-stt-v6-agent-text-input-echo-cancellation/
14. US patent 11,776,563, Textual echo cancellation: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11776563
15. Alexa Auto SDK, Loopback Detector: https://alexa.github.io/alexa-auto-sdk/docs/explore/features/loopback-detector
16. Microsoft, model-based echo cancellation: https://learn.microsoft.com/en-au/Azure/ai-services/speech-service/audio-processing-model-based-echo-cancellation
17. Meta-AF Echo Cancellation for Improved Keyword Spotting (ICASSP 2024): https://arxiv.org/abs/2312.10605
18. iPhonMatchNet, barge-in for user-defined KWS: https://arxiv.org/abs/2309.06096
19. Implicit AEC for KWS and device-directed speech (Amazon): https://arxiv.org/abs/2111.10639
20. Apple Forums, AirPods latency differs from AVAudioSession prediction: https://developer.apple.com/forums/thread/679274
21. Apple Forums, output latency of Bluetooth audio: https://developer.apple.com/forums/thread/126277
22. WebRTC AEC3, external delay estimator commit: https://webrtc.googlesource.com/src/+/8f32b6c18c18b280967569fdfd3252ba6a942124
23. Automotive Interiors World, robust voice for Spotify's Car Thing (2021): https://www.automotiveinteriorsworld.com/features/exclusive-developing-robust-voice-signals-for-spotifys-car-thing.html
24. webrtc-audio-processing (PulseAudio): https://www.freedesktop.org/software/pulseaudio/webrtc-audio-processing/
25. webrtc-aec3-kmp: https://klibs.io/project/Enaium/webrtc-aec3-kmp
26. Data augmentation for KWS under playback interference: https://arxiv.org/abs/1808.00563
27. Picovoice Porcupine: https://picovoice.ai/products/voice/wake-word/
28. Picovoice glossary (AEC): https://picovoice.ai/docs/glossary
29. Porcupine repo (languages): https://github.com/Picovoice/porcupine
30. protoVoice audio handling (echo guard): https://protolabsai.github.io/protoVoice/guides/audio-handling.html
31. Apple, CarPlay Audio App Programming Guide: https://developer.apple.com/carplay/documentation/CarPlay-Audio-App-Programming-Guide.pdf
32. Stack Overflow mirror, MPRemoteCommandCenter unavailable when mixing: https://kaweah.freedombox.rocks/kiwix/stackoverflow.com_en_all_2023-11/questions/61885518/mpremotecommandcenter-not-available-after-changing-audio-session-category
33. DSP Concepts press release, Car Thing (2021-05-20): https://prnewswire.com/news-releases/audio-weaver-provides-audio-front-end-for-spotifys-newest-exploration-a-limited-release-of-car-thing-a-smart-player-for-your-car-301296209.html
34. Digital Trends, Echo Auto: https://www.digitaltrends.com/cars/amazon-echo-auto/
35. OpenAI community, Realtime answers itself with mic+speaker: https://community.openai.com/t/realtime-api-starts-to-answer-itself-with-mic-speaker-setup/977801
36. AIProxy, OpenAI Realtime GA with Apple voice-processing I/O: https://www.aiproxy.com/updates/openai-realtime-ga/
