# ElevenLabs: how we use it and what is new

**Date:** 2026-12-02 | **Why:** the founder got an ElevenLabs grant and asked whether we use the service well. Nothing was changed, no ElevenLabs call was made, no credits were spent. Every model swap below needs founder approval.

## Short answer

- ElevenLabs today does **one job in the live game: it speaks the questions** (text-to-speech). It no longer listens to answers; OpenAI does that.
- Our models are **recent, not outdated**: all current voices were chosen in the last 6 weeks by blind listening tests. Most of what is new at ElevenLabs we already use (Eleven v4 Turbo launched 2026-09-28; we switched 2026-10-26).
- The biggest thing we leave on the table is not a model: it is **the grant budget**. We allow ~20,000 credits a day; the grant is ~90,000 a day. Past the limit, players hear the cheaper OpenAI voice.
- Two cheap, real quality levers we do not use yet: **pronunciation dictionaries** and **re-testing the newest models on Ukrainian and Slovak**.

## 1. How we use ElevenLabs today (facts, with files)

| Job | Model / setting | Where it runs | Source |
|---|---|---|---|
| Question and answer audio, English | `eleven_flash_v2_5`, speed 1.1, voice George | Backend, cached | `apps/quiz-agent/app/config.py` (`tts_language_styles`) |
| Slovak | `eleven_flash_v2_5`, speed 1.07, `language_code=sk`, George | same | same |
| Czech | `eleven_flash_v2_5`, speed 1.07, `language_code=cs`, voice Josef (native Czech) | same | same, `app/tts/voices.py` |
| Ukrainian | `eleven_v3`, stability 1.0 ("Robust"), George | same, 8 s limit | `app/tts/voices.py`, `app/tts/providers.py` |
| Default for any language without a style | `eleven_v4_turbo` | same | `app/tts/voices.py` |
| Output format | `mp3_44100_128` | same | `app/tts/providers.py` |
| Social/marketing video voice | Flash v2.5, George (Josef for Czech), speed en 1.15, sk/cs 1.1 | Offline, on the Mac, local cache | `apps/social-studio/cli/voice.ts` |
| Fixed app phrases and phase prompts | same voice and model as the app | Offline script | `scripts/generate_phase_prompts.py` |
| Bulk pre-generation of question audio | app's own TTS service, ElevenLabs only | Offline script on the server | `apps/quiz-agent/scripts/warm_question_tts.py` |
| Old live listening (Scribe v2 Realtime) | one-time token endpoint, **kept only for old app builds** | Backend | `app/api/routes/misc.py` (`/elevenlabs/token`) |
| Speech-to-text A/B baseline | Scribe v2 batch, comparison only | Dev script | `scripts/stt_compare.py` |

**Live hot path or not.** A question's audio is made once per unique text and language, then cached on the server disk and in private R2 storage. Players mostly replay cached clips; first reads of new questions call ElevenLabs. A slow ElevenLabs (over 6 s, Ukrainian 8 s) hands over to the OpenAI voice (`PRIMARY_TTS_TIMEOUT_S`, `app/tts/providers.py`). No LLM and no ElevenLabs call sits between a player's answer and the verdict.

**Protections.** Daily service-wide credit budget of 20,000 (`elevenlabs_daily_credit_budget`, `app/usage/elevenlabs_budget.py`), per-user caps (`app/usage/caps.py`), refusal alerts and balance checks (`app/monitoring/`). Over budget or on failure the OpenAI `tts-1` voice speaks (`TTS_FALLBACK_PROVIDER=openai`).

**Cost on record.**
- `eleven_v4_turbo` measured at 0.2 credit per character; multilingual_v2 was 0.4 (`config.py` comment). About 185 credits for a first read of one question on v2 (`docs/research/tts-provider-alternatives-2026-10-25.md`).
- Old planning figure: ~$0.0006 per answer in total, of which listening was ~$0.00054 (`docs/research/issue-93-cost-model-2026-07-08.md`). **That document is out of date**: it assumes OpenAI speaks and ElevenLabs listens, the reverse of today. Today listening is OpenAI `gpt-transcribe` and speech is cached ElevenLabs.
- The grant: 33 million characters for 12 months, "over 680 hours of Agents usage" (vendor page as quoted in `docs/research/agent-led-voice-quiz-2026-11-21.md`, which also notes two ElevenLabs pages disagree on the agent-minute conversion).

**Neighbouring providers.**
- Answer recognition: OpenAI `gpt-transcribe`, primed with the question (`app/voice/transcriber.py`, `stt_model`). ElevenLabs Scribe was dropped after the 2026-10-16 car replay: it heard nothing or nonsense where OpenAI heard the answer.
- Dictation (feedback, ratings, pack prompts): same OpenAI route (`app/api/routes/dictation.py`).
- On-device Apple speech: not used for answers. Apple's newer recogniser has no Slovak or Czech (`docs/research/stt-eval-harness-2026-10-10.md`).
- Backup voice: OpenAI `tts-1`. Gemini TTS and others were researched, not adopted.
- Music: no ElevenLabs Music or sound-effects use in code yet; a research note proposes it for jingles (`docs/research/ai-music-licensing-quiz.md`).

## 2. What ElevenLabs offers now and what is new

All from ElevenLabs pages fetched 2026-12-02. Where a page did not say, it is marked unverified.

**Speech (text-to-speech)**
- **Eleven v4 and v4 Turbo launched 2026-09-28.** v4 is the quality model ($0.08 per 1,000 characters), v4 Turbo the real-time one ($0.04, about 100 ms median). Both list 90+ languages including Slovak, Czech, Ukrainian. v4 has **no speed slider and no style slider**. Since 2026-11-23 both accept 100,000 characters per request (was 10,000). [Changelog](https://elevenlabs.io/docs/changelog) · [Models](https://elevenlabs.io/docs/overview/models) · [v4 page](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4)
- Flash v2.5 ($0.04, about 100 ms) still lists 32 languages including sk/cs/uk. By default it does **not** normalise numbers (it is off for speed); the docs say Multilingual v2 does that better. We already spell numbers out in code (`app/tts/number_normalization.py`), which is the right workaround. [Models](https://elevenlabs.io/docs/overview/models)
- Eleven v3 ($0.08, 5,000 character limit) is what Ukrainian uses; `eleven_v3_conversational` (about 165 ms) exists for agents.
- **Pronunciation dictionaries:** create rules ("replace this spelling with that", or IPA phoneme rules), pass up to 3 per request. November additions: a model picker in the preview, hosted-tool support (2026-11-16/17). Which of our models honour phoneme rules (not just replacement) is **unverified**; the API pages did not say. [API reference](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) · [Create dictionary](https://elevenlabs.io/docs/api-reference/pronunciation-dictionaries/create-from-rules)
- Other request options: `seed` (more repeatable output), `apply_text_normalization` (auto/on/off), previous/next text for smoother prosody, Opus output, and since 2026-10-12 optional audio effects (reverb, background noise). Not needed by us today.
- Models marked deprecated: `eleven_turbo_v2_5` / `v2` (replace with Flash). We use neither. Multilingual v2 is "previous generation" but not deprecated.

**Listening (speech-to-text)**
- **Scribe v3 (batch, `scribe_v3`) and Scribe v3 Live (`scribe_v3_live`) released 2026-11-09.** Vendor claims: 27% fewer word errors than Scribe v2 (batch) and 44% lower "meaning" error rate than v2 Realtime, measured on FLEURS (clean read speech, not car noise). Up to 1,000 keyterms in batch, which matches how we prime recognition with the question. Slovak, Czech, Ukrainian are in the "excellent, 5% error or less" tier on the page, but that table is given for Scribe v2, not v3. [STT page](https://elevenlabs.io/docs/overview/capabilities/speech-to-text) · [Scribe v3 post](https://elevenlabs.io/blog/scribe-v3)
- **Price cut 2026-11-17:** all Scribe models are $0.20/hour batch and $0.22/hour realtime on self-serve and Business plans. [Pricing](https://elevenlabs.io/pricing/api). Our old planning figure was $0.39/hour for realtime.
- Realtime now honours silence thresholds down to about 0.19 s (2026-10-26) and has a `turn_prediction` end-of-speech mode (2026-10-12).
- No independent noise test of Scribe v3 in sk/cs/uk found. Unverified for car audio.

**Voice agents**
- Agents price: $0.08 per minute for the speech engine, language model billed on top. "Eleven Realtime" (v1 Mini / Max) opened to all agent workspaces 2026-11-02. Swift SDK 4.0.0 stable on 2026-11-23. Default agent model changed to Gemini 3.5 Flash. [Changelog](https://elevenlabs.io/docs/changelog)

**Sound and music**
- **Sound effects v3** (`eleven_text_to_sound_v3`) default since 2026-11-02; v2 removed 2027-03-01. WAV output and a zero-retention option added. $0.12 per minute. [Pricing](https://elevenlabs.io/pricing/api)
- **Music v2.5** (`music_v2_5`), $0.15 per minute; `music_v1` removed 2027-01-31. Video-to-Music accepts up to 10 videos (2026-10-19), useful for the marketing reels. Licence limits for self-serve plans are in our earlier note (`docs/research/ai-music-licensing-quiz.md`).

**Voices**
- Fine-tuning of Professional Voice Clones for v4 and v4 Turbo opened to all workspaces 2026-11-02. A `clone_strength` setting arrived 2026-10-26.

## 3. Comparison: where we stand

**On an outdated or pricier model?** No. The cost review of 2026-10-25 moved us off Multilingual v2 ($0.08) to v4 Turbo and Flash ($0.04). The one pricier-than-needed spot is Ukrainian on `eleven_v3` ($0.08, ~3.5 s per question instead of ~1.6 s). It was picked by a native-speaker test on 2026-11-18, after v4 Turbo failed it, so it is not an error, but **full v4 (not Turbo) was not part of that test** as far as the docs show (`app/tts/voices.py`, `docs/issues/issue-231-ukrainian.md`). Verify before relying on this.

**Settings probably suboptimal.**
- *Daily budget 20,000 against ~90,000 a day of grant* (`config.py`). Each day it trips, new questions are spoken by the backup voice until midnight UTC. This is the clearest waste of the grant. Question audio is cached, so even a 4x raise is cheap to run.
- *Flash v2.5 for en/sk/cs.* It was chosen for the `speed` setting (v4 does not honour it) and passed the 2026-11-18 listening test with `language_code`. It is a trade, not a mistake: Flash is the lowest-latency model, but v4 is described by ElevenLabs as a "net upgrade" in quality. We chose speed over the newest quality.
- *Pronunciation of names and terms in sk/cs/uk quiz text is entirely left to the model.* No dictionary is used anywhere (`app/tts/` has none). Quiz questions are full of names (people, places, brands), where models misplace stress.
- *Stale text:* `app/usage/elevenlabs_budget.py` still says "Starter is 30k credits a month and cannot be topped up", and `docs/research/issue-93-cost-model-2026-07-08.md` has the providers reversed. Only comments and docs; no behaviour.

## 4. Opportunities, ranked (player impact vs effort)

| # | Opportunity | Player impact | Effort | Type |
|---|---|---|---|---|
| 1 | **Raise the daily credit budget** from 20,000 toward the grant's ~90,000 a day (watch the balance alert). Fewer players hear the backup voice. | High (consistent host voice) | Tiny (one setting) | **Safe technical swap.** No model or audio change. |
| 2 | **Pronunciation dictionary** for recurring hard words per language (names, brands, foreign terms; Ukrainian stress first). Build the list from complaints in the feedback inbox and the question corpus; test on a few dozen clips. | Medium-high, grows with content | Medium (list + one request field + new cache key) | **Safe technical swap** if the audio only gets better; listening test first (quality must not drop). |
| 3 | **Blind test of full `eleven_v4` against today's Flash (en/sk/cs) and `eleven_v3` (uk)**, same voices, 10 real questions per language incl. numbers and names. Under the grant, price ($0.08) no longer decides. v4 has no speed setting, so pace would be lost; test at normal speed and judge both. | Medium (maybe nicer voice; Ukrainian ~2 s faster) | Low-medium (test) | **Product decision for the founder** (changes the host's sound). |
| 4 | **Native Slovak voice**, as already done for Czech (Josef). Slovak is read today by George (a British-English library voice) with `language_code=sk`; he won the 2026-07-26 test, but Czech showed a native voice sounds better. Check the ElevenLabs voice library for a native Slovak male voice (**unverified that one exists**) and blind-test it. | Medium-high for Slovak players | Low (config, new cache keys) | **Product decision for the founder** (a voice change, like Czech was on 2026-11-19). |
| 5 | **Re-run the car-recording comparison with Scribe v3** (batch, $0.20/hour, keyterms) against `gpt-transcribe`, using the existing replay corpus and `scripts/stt_compare.py`. Not to replace anything unless it clearly wins in noise. Chance of a second opinion when OpenAI mishears. | Medium if it wins, otherwise none | Low (script exists; cost cents) | **Safe technical swap**, only after the replay shows a clear win; the founder approves any switch. |
| 6 | **Own host voice** via Professional Voice Clone fine-tuned for v4 (opened to all workspaces 2026-11-02), or Voice Design, so Trubbo's host sounds like a brand, in all four languages. | Medium (brand), unknown quality | Medium-high | **Product decision for the founder.** |
| 7 | **Jingles, stingers and reel sound** with Music v2.5 and SFX v3; Video-to-Music for the weekly reels. Small and cheap; earlier note already recommended it. Check the self-serve licence limits first. | Medium (feel of the app and reels) | Low-medium | **Product decision for the founder** (a sound for the app and brand). |

**Not recommended now.**
- *ElevenLabs Agents / Eleven Realtime as a live host.* Our own research found any full live host costs a free user 15 to 90 times more than today, puts a language model on the hot path, and ElevenLabs' live listening failed in the car (`docs/research/agent-led-voice-quiz-2026-11-21.md`). The grant (about 40,800 agent minutes a year by one page's conversion, pages disagree) covers roughly 16 rounds a day. Revisit only if Scribe v3 Live passes the car test and the founder wants a hosted mode.
- *Moving listening back to ElevenLabs.* Not before item 5 shows a win.

## 5. What could not be verified

- Whether our models honour phoneme-type pronunciation rules (only alias rules assumed) and the dictionary size limits.
- Credits-per-character for Flash v2.5 and v4 on the grant plan (only v4 Turbo 0.2 is measured by us; the pricing page lists dollars).
- Scribe v3 accuracy on Slovak, Czech, Ukrainian in noise; the page's tier table covers v2.
- Whether a native Slovak voice exists in the voice library.
- The changelog page is long (258,000 characters); entries before 2026-09-28 and the last 58,000 characters were not read, so launches from June to September may be missing from this list.
- The grant terms and remaining balance (not visible from public pages); the "680 hours of Agents" figure is the vendor's and two pages disagree.
- Free-form claims by vendors (27%/44% lower errors, 100 ms latency) are vendor numbers on clean test speech.

## Sources

- [ElevenLabs changelog](https://elevenlabs.io/docs/changelog) (read 2026-12-02, entries 2026-09-28 to 2026-12-01)
- [Models](https://elevenlabs.io/docs/overview/models) · [Text to speech](https://elevenlabs.io/docs/overview/capabilities/text-to-speech) · [Eleven v4](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4)
- [Text-to-speech API reference](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) · [Pronunciation dictionary API](https://elevenlabs.io/docs/api-reference/pronunciation-dictionaries/create-from-rules)
- [Speech to text](https://elevenlabs.io/docs/overview/capabilities/speech-to-text) · [Scribe v3 post](https://elevenlabs.io/blog/scribe-v3)
- [API pricing](https://elevenlabs.io/pricing/api)
- In repo: `docs/research/tts-provider-alternatives-2026-10-25.md`, `docs/research/agent-led-voice-quiz-2026-11-21.md`, `docs/research/ai-music-licensing-quiz.md`, `docs/research/issue-93-cost-model-2026-07-08.md`
