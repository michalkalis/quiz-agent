# social-studio

Renders Trubbo's social posts from approved questions (#210 — Marketing on social networks, sub-task 210.3). Remotion + TypeScript, everything local and free; the only paid call is the opt-in `--make-voice` below.

Spec: [content plan](../../docs/issues/issue-210-content-plan.md) · [issue](../../docs/issues/issue-210-social-marketing.md).

## Compositions

| Id | Size | What |
|---|---|---|
| `FiveSeconds` | 1080×1920, ~15–19 s | hook (1.5 s) · question read by the app voice with word captions · 3 s countdown, monkey thinking · answer + one line why · end card |
| `ABC` | 1080×1920 | same, with the options on the card and "Comment A, B or C" during the countdown; the right option lights up |
| `Sound` | 1080×1920, ~18 s, round of 3 ~55 s | "Guess the sound" (`npm run sound`): flat red and one large text · the series name, read aloud, over the thing the sound comes out of (`--source speaker` or `gramophone`, moving with the sound) · a plain question read by the app voice · the whole sound with a 3, 2, 1 countdown · the answer with its real photo in colour |
| `CarouselSlide` | 1080×1350 still | `cover` · then `question` and its `answer` right after it (founder 2026-11-04; max 4 questions, Instagram takes 10 slides); release carousels: `cover` with its own `title`/`sub`/`swipe`, then `feature` slides (one line + a window of the real App Store screenshot, `shot`) |
| `Pinned` | 1080×1920, ~14 s, silent | pinned launch reel: "now on the App Store" line (or its own `line`, e.g. a release reel) · the App Store screenshots (`public/store/`, copied on `npm install` from `apps/ios-app/Hangs/fastlane/screenshots`) · end card |
| `AppDemo` | 1080×1920, = cut length + 3.2 s end card | tap-through promo of a simulator screen recording: phone bezel on the flat category colour (text in the tint's text colour, player bubble white), cuts/speed-ups, tap marks (iOS show-touches style), a subtle spotlight on the element in focus (soft-edged light dim around it, glides within a shot), spring zooms (a zoom that starts on a cut starts at once), the app's voice clips, kinetic voice captions, player speech bubbles, feature chips, big title words, step lines (what happens on screen, up to two lines), optional hook + shared end card (optional `endWord`, `endAudio`). All text stays inside SAFE with a clear gap above the phone; zooms bring their point up under the caption band and the phone is clipped well below it. Script JSON in recording time, types in `src/demoTypes.ts`, example `demo/example-en.json` (placeholder recording from the store screenshots): `npx remotion render src/index.ts AppDemo out/demo.mp4 --props=demo/example-en.json`. Real scripts `demo/round-en.json` (a round in 25 s: Reads. Listens. Explains. Or tap. Scores. Free., with the player's own voice) `demo/fourwords-en.json` (Reads. Listens. Explains. Free.) `demo/round-en-v3.json` (a round step by step, then Together, ordered packs and fun questions in 34 s) `demo/round-en-v4.json` (Home and Start, the round step by step, then narrated stills of Together, packs and fun questions in 27.7 s) `demo/round-en-v5.json` (the round step by step, then Together on the guest's phone, narrated, in 23 s) `demo/round-en-v6.json` (the round, then one crossfaded run of local multiplayer, the reveal and a custom pack, all voices normalised to -16 LUFS, in 29.5 s) `demo/round-en-v7.json` (as v6, but the whole video is one crossfaded run and part 1 has no highlights: the camera eases to each beat, 28 s) `demo/round-en-v8.json` (as v7, opening on a Home intro that says what the app is, and a longer local multiplayer beat that explains it, 32.8 s) and `demo/round-en-v9.json` (narrated step by step with word-by-word `said` captions, the whole phone by default (`restScale`) and eased zoom-ins on what the voice talks about, 50.7 s; built by `public/demo/rec/v9/v9.py` from `round8.mp4`) and `demo/round-en-v10.json` (as v9, plus word captions for the app's own lines and a marker underline on the active element, `public/demo/rec/v10/v10.py`) play footage from `public/demo/rec/` (gitignored: trimmed recordings `round9.mp4` / `round8.mp4` / `round7.mp4` / `round6.mp4` / `round5.mp4` / `round4.mp4` / `round3.mp4` / `round2.mp4` / `round.mp4`, the app's voice clips, the player's answer clip, the narrator clips). Optional `intro`: a few quick full-screen lines on the category colour before the recording, each read by the narrator with word-by-word fill, hard cuts (`src/IntroCards.tsx`); a card's optional `drawing` (e.g. `illustrations/step2-answer-card.svg`, copied from `docs/design/illustrations/web-steps` on `npm install`) puts one house drawing above the line, shifted per drawing so its visual weight sits on the title's axis; used by `demo/promo-hp-sk.json` / `demo/promo-hp-en.json` (promo B, a quiz on the topic you choose: a Harry Potter custom pack of 10, built by `public/demo/rec/hp/build.py`) |

Background colour follows the category (`src/theme.ts`, same mapping as the app: geography cobalt, history mandarin, science mint, movies-music rose, sports yellow, food-everyday violet, entertainment lime) so a series does not look identical. Copy (hooks, end card, carousel) is per language in `src/copy.ts` (en / sk / cs). Question and answer texts take the largest size their card allows (`fitSize`), one answer card serves reels and carousels (`AnswerCard`), cards have no shadow, and `src/text.ts` keeps one-letter words off line ends. No music is baked in; no dashes as punctuation in on-screen text (`cli/shape.ts` strips them).

## Use

```sh
npm install                      # also copies fonts + mascot from apps/website/src
npm run render -- <question-id>  # mp4 + cover jpg into out/ (gitignored)
npm run render -- <id> --lang sk --format abc --hook 2 --out ~/Movies/trubbo
npm run render -- <id> --app-clips --make-voice  # old path: the app's prod clips; --make-voice has the app's TTS make a missing one
npm run render -- question.json  # hand-written input, see cli/shape.ts (QuestionInput)
npm run render -- --carousel <id>,<id>,<id> --part 4
npm run render -- --release demo/release-1.4.json   # release announcement: carousel + silent Pinned reel per language into out/release-1.4/
npm run coverage                 # how many approved questions already have a voice clip
npm run studio                   # Remotion preview
```

A question id is fetched **read-only** from prod: `scripts/fetch_question.py` is piped into the prod API container on the Hetzner server (`ssh trubbo-prod` + `docker exec`; SELECT in a read-only transaction, R2 GET only), so no prod secret leaves the server. Only `review_status = 'approved'` rows (and approved translations for `--lang`) are accepted. Rows are cached in `.cache/rows/` for 6 hours only, because approved question text can be rewritten in place.

## Weekly batch (210.4)

```sh
npm run batch -- --dry-run       # show next week's picks only
npm run batch                    # pick, render into out/<week>/, write batches/<week>.json
npm run batch -- --monday 2026-11-02
npm run batch -- --monday 2026-12-07 --fixed xmas.json   # hand-picked slots (e.g. a Christmas round), the picker fills the rest
EXTRA_VOICES=3 npm run batch -- --seed   # launch posts: 6 per account on the weekend before, added to that week's manifest
```

- **Week per account** (`plan()` in `cli/batch.ts`): Mon one question · Tue carousel (4 questions, each answer on the next slide) · Wed round of 3 · Thu A, B or C (a one-question reel when no reviewed MCQ fits, as on SK/CZ) · Fri round of 5 · Sat carousel · Sun round of 3, for the EN and SK/CZ accounts (one language per post, sk/cs alternating, flipped weekly). Every reel goes to Instagram, Facebook, YouTube Shorts (the account's own channel, title in the manifest's `youtube`) and TikTok.
- **Fixed slots** (`--fixed <file>`): a JSON list of `{day, account, ids, openLine?, firstLine?, tags?, note?}`; those slots keep the given questions (a round opens with `openLine`, the caption with `firstLine` and the extra hashtags), the picker fills the rest.
- **Picks**: approved native rows (`--candidates` in `scripts/fetch_question.py`, read-only), founder/rater score first, then fresh pop culture; the EN account skips local questions, SK/CZ keeps sk/cz ones. Reels need a voice clip: existing ones are used first, the slots with the fewest clips (MCQ, cs) get the weekly voice budget.
- **Opening test** (founder 2026-12-31): one of an account's two one-question reels a week starts straight with the question (`--opening plain`), the other with the opening line; days swap between accounts and weeks. The manifest's `opening` says which, for the comparison.
- **Never repeat**: `batches/*.json` are committed and are the posted log; a question in any earlier manifest is never picked again. `batches/voice-ledger.json` (committed) holds the 5-clips-per-7-days cap.
- **Captions**: fixed per-language templates in `cli/captions.ts` (question first, prompt, app named every 3rd post, 3–5 hashtags), no model.
- **Approval page**: `review/index.html`, published as the claude.ai artifact https://claude.ai/artifact/TmE5zjEF8kn1yKyFMpzzj5 (same URL every week) with `capabilities: {db: {}}` and files `batch.json` ← `batches/<week>.json` (or `{"session": …, "weeks": [<manifest>, …]}` for several weeks on one page), `media/<file>` ← `out/<week>/<file>` (drop last week's media with `null`). The founder's decisions land in the artifact's `decisions` collection (doc `<week>_<key>`: status `approved` / `rejected` / null, note), read back with ArtifactData.

## Critic

Every batch and every new look goes through the `social-critic` agent (`.claude/agents/social-critic.md`) before the founder sees it (founder, 2026-12-29). It gets only the finished files and captions, never the reasons behind them. Fix what it finds or say why not, then build the approval page.

## Guess the sound

```sh
npm run sound -- penguin,hen --lang sk                  # two reels, one sound each
npm run sound -- jaguar+hen+penguin --lang en           # one reel, a round of three
npm run sound -- --plan sounds/plan-2026-W53.json       # every post of the plan + batches/<week>.json for the approval page
npm run sound -- penguin --silent --still=600,-2300     # stills without the voice (negative = from the end)
```

- Texts: `sounds/questions.json`, the fact-checked sound questions of the app (#267 — sound questions) plus an opening line per language. Clips and their rights come from `apps/quiz-agent/app/sounds`; a clip without rights there is refused, and a CC BY author is credited on the answer card and in the caption.
- A new sound needs a cut-out photo `public/looks/<art>-cut.png` (author and licence in `sounds/photos.json`) and its place in `PLACE` in `src/SoundPhoto.tsx`. `hookPart: [from, to]` (ms) picks the part that opens the video when the start of the clip gives the answer away or does not fit the opening line.
- `--sound-first` (also with `--plan`): the sound and the question are there from the first frame. Before publishing, draw the areas TikTok covers on frames of the finished video: 96 px off each side, from y=850 the right 230 px, from y=1480 the caption. No text may touch them or a photo.
- Runs in the cloud too, without the voice: `REMOTION_BROWSER=/opt/pw-browsers/chromium_headless_shell npm run sound -- … --silent`.

## Publishing to Instagram (210.5)

The Instagram API (with Instagram Login, own Meta app, Standard Access) has no scheduling, so we schedule ourselves:

```sh
# after the founder approved the week (decisions read with ArtifactData into a JSON list), from the main checkout:
uv run --no-sync python apps/social-studio/scripts/stage_week.py 2026-W44 decisions.json [media dir]   # add --wrangler where .env R2 keys are stale (uses `wrangler login`)
uv run --no-sync python apps/social-studio/scripts/ig_tokens.py   # refresh tokens, copy to GitHub secrets
# commit batches/<week>.json through a PR before Monday
```

- **Stage**: approved posts' media go to the public `quiz-images` R2 bucket under `social/<week>/`; the manifest gets `status`, `publish_at` (18:00 London for EN, 18:00 Bratislava for SK/CZ, stored in UTC) and `media_urls`.
- **Carousels are posted by hand** (founder 2026-11-04): they get music, which only the Instagram app can add (the API's audio is for reels only, and only with Facebook Login). `stage_week.py` marks them `manual`; `python3 apps/social-studio/scripts/export_manual.py <week>` puts each one into iCloud Drive/Trubbo Instagram/<week>/ (slides 01.jpg… + popis.txt with caption and time). The accounts are business accounts, so the app offers Meta's royalty-free Sound Collection.
- **Publish**: `.github/workflows/social-publish.yml` runs `scripts/publish_due.py` hourly. Reels (cover = the jpg, shared to feed, labelled AI-generated because of the synthetic voice) and carousels; a post already on the account (same caption) is skipped, so reruns never double-post. A failure or a post that missed its 24 h window turns the run red. Manual run: `gh workflow run social-publish.yml -f mode=check` (tokens + quota) or `-f mode=dry-run`.
- **Not on Facebook**: every reel also goes to the account's Facebook Page; a post with `"facebook": false` stays off it (the drawn stories, `batches/2026-W53-stories.json`).
- **Release announcements** (#265, 1.4): `batches/release-<version>.json` holds the posts with status `hold`, no date and no media. Its name does not match the publisher's `*-W*.json` glob, so nothing goes out before the version is live. On release day: set `date`, stage it (`stage_week.py release-1.4 decisions.json apps/social-studio/out/release-1.4`), then rename it to `<week>-release-1.4.json` in the PR that schedules it.
- **Tokens**: `IG_TOKEN_IG_EN`, `IG_TOKEN_IG_SKCZ` in the root `.env` (from the Meta dashboard, 60 days), refreshed and copied to GitHub secrets by `ig_tokens.py` with every weekly batch. An expired token cannot be refreshed: generate a new one in the dashboard.

## Voice and captions

- **Voice** = the clip the app already made for that question, looked up in the private R2 TTS store under the app's own cache key (spoken text + voice). If there is no clip, the reel is rendered **without voice** (silent reading pace) and the CLI says so.
- **Social voice** (default since founder 2026-11-18): the reels voice exactly what the app reads (question with its options, the answer, the explanation; texts from `fetch_question.py`'s `app_texts`) themselves, in the app voice George on ElevenLabs Flash v2.5 at a calm pace, en 0.95, sk/cs 1.0, about 155 and 140 words a minute (`cli/voice.ts`; founder 2026-12-07: the earlier en 1.15 and sk/cs 1.1 felt too fast; an artificial speed-up sounded robotic). The app's loudness step is applied, clips are cached in `.cache/voice/` by text + settings and logged in the voice ledger; nothing goes to the app's R2. Needs `ELEVENLABS_API_KEY` (load the root `.env`). `--app-clips` brings back the old path below.
- **`--make-voice`** (founder 2026-10-22, opt-in, only with `--app-clips`): for a question without a clip, `fetch_question.py --ensure-audio` runs the app's own `TTSService` on the prod machine. It speaks exactly what the app reads (shipped client capabilities, MCQ options included) in the app voice and stores it in R2 under the app's key, so a player who later gets the question hears the same clip and nothing is paid twice. ElevenLabs only (no fallback voice), refused past the app's ElevenLabs daily budget. The CLI prints the characters used and keeps a local ledger (`.cache/voice-ledger.json`) that stops at **5 clips per 7 days** (the ElevenLabs plan has no top-ups).
- **Speed**: every voice clip in a reel or round plays at `VOICE_RATE` (`src/timing.ts`; 1.0 for now: founder 2026-11-18, 1.2× sounded robotic, a natural faster voice is pending) with its pitch kept (Remotion renders `playbackRate` with ffmpeg's atempo). The CLI divides every time measured on a clip (length, word captions, MCQ option marks) by it; the silent reading pace stays as it was.
- **Explanation on the answer card** (reels and rounds) = the whole explanation, as the voice reads it (founder 2026-11-18); the font shrinks to fit (`src/fitWhy.ts`). Carousels and the old `line` reel style show only its first full sentence (the why line).
- **Word captions**: whisper.cpp runs locally (`@remotion/install-whisper-cpp`, release 1.5.5, multilingual `base` model, installed into `.cache/` on first use). Its word timestamps are mapped onto the on-screen words by character position, so spelled-out numbers and read-aloud MCQ options in the clip still line up.
- ffmpeg/ffprobe and Chrome come from Remotion itself (chrome-headless-shell), not from the system.

## Licence note

Remotion is free for companies of up to 3 people (our case); re-check the [licence](https://www.remotion.dev/license) if the team grows.
