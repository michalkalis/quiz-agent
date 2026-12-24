# Growth: playful videos, 3D mascot, app and web feel (2026-12-22)

**Ask (founder):** use Opus 5.6 for design; find how to do socials (videos, 3D, trends, skills and plugins); make app and web feel a bit more like a game. Goal: more downloads and sales.
Builds on `growth-strategy-2026-10-21.md`, `organic-growth-channels-2026-12-01.md`, `social-reels-hook-rate-2026-10-23.md`. Labels: **O** official, **D** data, **S** secondary or vendor, **U** unverified.

## Where we are (measured 2026-12-22)

| What | Number |
|---|---|
| First downloads, 2026-11-22 to 12-21 (App Store Connect) | 15; no purchases in the report |
| App Store ratings (iTunes lookup) | SK 0, US 0, CZ 1 |
| Instagram EN / SK&CZ, all posts | 2,939 views in 35 posts, 8 followers / 3,276 in 34, 5 followers |
| TikTok SK&CZ / EN (via Buffer) | 4,126 in 27 posts / 2,278 in 27; EN last 10 posts: 1 view in total |
| Facebook, both Pages | 32 views in 58 posts |

Reading: reach is the bottleneck. At this volume no change in the app, the website or the paywall can show up in sales.

## Findings

1. **Big quiz videos make the viewer perform or pick a side**: say it on the beat, "don't say the same as me", two characters both claiming to be right (**D**, YouTube counts, several are long landscape videos: [Mango Quiz](https://www.youtube.com/watch?v=6Y3YPDXlPAo), [BallNations](https://www.youtube.com/watch?v=N5f9htPqlZc), [say it on beat](https://www.youtube.com/watch?v=1t4-CL-rIT4)). Our reels are a still card and never ask for a voice, although voice is the product.
2. **No 2025 to 2026 quiz or word app with published installs from short video was found.** Small apps with numbers lean on a person on camera ([S](https://agniverse.co/apps-that-grew-from-tiktok-ugc)). One vendor study: median 2,951 views speaking on camera against 387 faceless ([S](https://joltexclamationpoint.com/research/face-vs-faceless), correlation).
3. **3D as such has no evidence of helping.** It is a way to get a character and movement for free, not a trend that brings installs by itself.
4. **Rules.** Instagram since 2026-12-02: unlabelled realistic AI video or audio is not recommended; cartoons need no label ([O](https://transparency.meta.com/enforcement/taking-action/transparency-for-ai-generated-media)). Our voice is realistic, so the label stays on. YouTube names generic templates as not monetisable ([O](https://support.google.com/youtube/answer/1311392)); no source says the label or API posting cuts reach.
5. **Local content works better for us** (own data), and a 981-subscriber SK/CZ channel gets 29 to 53 thousand views on several-minute national quizzes ([Kvízátor](https://www.youtube.com/watch?v=_GqEiIm8k9s), **D**).
6. **Animation evidence is thin:** Duolingo's streak animation gave +1.7 % seven-day retention ([O](https://blog.duolingo.com/how-duolingo-streak-builds-habit/)). Nothing found on installs or purchases.
7. **The website said 30 free questions a month; players get 150, 30 of them by voice** (server default, no override on production, App Store text agrees).

## Tools

- **Chosen: three.js inside our Remotion project** (`@remotion/three`). Free, local, about a minute per video, one mascot model for videos, web and app clips.
- Worth adding when app or web motion work starts: [emilkowalski/skills](https://github.com/emilkowalski/skills) (motion, text only, MIT), [SwiftUI expert skill](https://github.com/AvdLee/SwiftUI-Agent-Skill) (MIT), Anthropic `frontend-design`. Nothing installed yet.
- Not now: HyperFrames (duplicates Remotion, telemetry), impeccable (hooks on every edit), Rive (splash screen unless paid), Hunyuan3D (licence excludes the EU), Blender MCP (not needed; headless Blender is the next step if the code model stops being enough).
- Generated video costs about 0.25 to 0.75 USD per 5 s (Veo 3.1 Lite and Fast on fal.ai). Not needed for a cartoon mascot.
- Opus 5.6: keeps visuals simple unless asked for more; ask for better visuals and name the patterns to avoid ([O](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6)).

## Made in this session

- 3D mascot (`apps/social-studio/src/three/Monkey3D.tsx`) with gaze, brows, hands and a mouth driven by the voice.
- Three videos: `same-sk` (say it out loud, not the same as me), `race-sk` (A or B as a race), `koala-en` (skit with a wrong guess). `npm run scene -- scenes/<name>.json`.
- Three app proposals as clips (`AppResult`, `AppRoundEnd`, `AppHome`).
- Website fix prepared on a branch: free tier and an install button after the demo question.

## Proposed test (two weeks)

Stop the flat cards; post three to four character videos a week per account, mostly Slovak and Czech; add founder takes if he films. Compare the median views and skip rate with today's ~85 views per reel. Keep what doubles the median, drop the rest. Decide on app store and paywall work only once downloads pass roughly 100 a month (judgement).

## Not verified

Why EN TikTok gets no views; vertical performance of the formats in finding 1; Reddit (archive was down); website traffic.
