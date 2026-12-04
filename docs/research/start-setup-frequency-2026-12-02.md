# Start setup: how often, skip, and the onboarding clash (2026-12-02)

Context: #253 (start setup before playing). The founder approved a top-right "Skip" and a visible "Next" button. He now asks how often the setup should return, and how to avoid a second onboarding right after the first one. Code refs are from `origin/main`.

## A. Recon: what the app does today

**First-run onboarding.** It has 2 pages: Microphone, then Voice commands. A third "denied" page appears only if the player refuses the microphone (`ViewModels/OnboardingViewModel.swift:5-12,20-25`).
- Page 1 shows the AI services disclosure and asks for the microphone, with "Maybe later" (`Views/OnboardingView.swift:230,250,279`).
- Page 2 asks for speech recognition, with "Not now" (`OnboardingViewModel.swift:98-110`).
- There is no sign-in, name, language or play-style question, so there is no direct overlap with the setup. Both are setup flows, though: the player experiences them as one long run of "answer us before you can play".
- The onboarding can be replayed from Settings: "Replay intro" (`Views/SettingsView.swift:576`).

**What follows it on first launch.** The start setup comes straight after. `ContentView.swift:83-88` calls `startSetup.onboardingFinished` the moment the onboarding completes. The gate then presents with trigger `first`, because no setup has been finished yet (`StartSetupGate.swift:65-66,86-89`). So a new player sees about 2 onboarding pages, then 2 to 3 setup screens, before Home.
- Existing players who update also get the `first` trigger on their next launch, because `start_setup_completed_at` is empty for them.

**When it returns.** It returns on a launch or return from the background in three cases (`StartSetupGate.swift:5-11,37,65-70`):
- it was never finished;
- 2 h or more since the app went to the background;
- the first return on a new calendar day.

It never appears over a friend's quiz link or a game invite, during a running quiz, while CarPlay is in front, or when Home is not at rest (`:104-105`). The only off switch is for UI tests (`Utilities/AppState.swift:83-94`), so there is no server flag to tune or turn it off.

**Today it cannot be skipped.** There is no close, nothing is preselected, and a tap moves to the next screen (`Models/StartSetupFlow.swift:5-12`; plan `docs/issues/issue-253-start-setup-and-quick-timing.md:15,28`).

**Where the choices can be changed without the setup.** Home has a "How you play" card under the category deck (`Views/HomeView.swift:282,305,311-313`). It opens a sheet with language, difficulty, who's playing (this phone / with kids), pace, audio and question count (`Views/Home/HomePlayStyleSheet.swift:5-26`). The card's summary already shows the current choice, e.g. "Fast · By voice · 8 questions" (`ViewModels/QuizViewModel+PlayStyle.swift:26-40`). Multiplayer has its own Together tab. The Settings screen has no pace or audio rows.

**Defaults and persistence.** Pace defaults to relaxed (`quickGame=false`) and audio to on (`silentMode=false`) (`Models/QuizSettings.swift:184-185,334-336`). The setup writes into these same Home settings, so every pick persists across launches (`QuizViewModel+PlayStyle.swift:53-61`). The setup itself, however, starts with nothing selected every time.

**Why it returns daily.** The plan's goal (`issue-253:9`) says the player goes through a short setup "at each new play" that "cannot be skipped, so they learn what options the app has". Memory of 11-29 adds: "annoying on purpose: the player learns the options instead of tapping past". The 2 h / new day rule approximates the founder's "start of a session, at least once a day" (`issue-253:16`).
- The "situation changes" idea (car today, kids tomorrow) shows up in the per-option tags: In the car, Home on the couch, On public transport, When others are asleep (`issue-253:31`).
- So the setup serves two purposes: (1) discovery of the modes and (2) a per-session context check. Purpose 1 is spent after the first time or two. Only purpose 2 can justify returning.

**Analytics (`Services/AnalyticsEvent.swift:112-118,283-286`).**
- Events: `start_setup_shown{trigger: first|away|new_day}`, `start_setup_completed{who,pace,sound}`, `home_play_settings_opened`, and `onboarding_finished{outcome}`.
- Missing:
  - whether the picks *differ from the previous ones*, which is the key metric: if most returning players pick the same thing, the re-ask is pure friction;
  - skip and abandon, meaning the setup was shown but the player left the app;
  - time spent in the setup.

## B. Desk research (E = evidence, O = opinion/guideline)

- [Apple HIG, Onboarding](https://developer.apple.com/design/human-interface-guidelines/onboarding) (O). It says onboarding should be "fast, fun, and optional", to "Postpone nonessential setup flows or customization steps", and to "Provide reasonable default settings so most people can immediately start". It also says that if people skip a tutorial, "don't present it again on subsequent launches", and to put it somewhere findable, such as Settings.
- [Apple HIG, Launching](https://developer.apple.com/design/human-interface-guidelines/launching) (O). It says "Launch instantly" and "Restore the previous state when your app restarts so people can continue where they left off". A daily re-ask with nothing preselected runs against both.
- [NN/g, Mobile-App Onboarding components](https://www.nngroup.com/articles/mobile-app-onboarding/) (O, 2020). Its advice is to avoid onboarding where possible, with a "highly visible Skip". Asking for information is justified only when the app needs the user's context to work, and tips in context beat front-loaded ones.
- [NN/g, Mobile tutorials study](https://www.nngroup.com/articles/mobile-tutorials/) (E, small). Players who did the tutorial and players who skipped it reached the same task success (91% vs 94%). Those who skipped rated the app *easier* (SEQ 5.49 vs 4.92). This comes from a snippet; the full article was not read.
- [NN/g, Modal & nonmodal dialogs](https://www.nngroup.com/articles/modal-nonmodal-dialog/) (O). Interruptions help only when relevant to the current task. A blocking step is justified only when missing information stops the process. Here it does not, because defaults exist.
- [Android, Requesting permissions](https://developer.android.com/training/permissions/requesting) (O, platform norm). "Don't block the user", always let people cancel, and "persistent nagging to reconsider is not respectful". After 2 denials the system stops asking.
- [Chrome quiet prompts, USENIX Security 2021](https://www.usenix.org/conference/usenixsecurity21/presentation/bilogrevic) (E, A/B test, 40M users). Quieter prompts cut dismiss/deny actions by up to 30% at under 5% cost in grants. Chrome goes quiet after 3 denials in 28 days, which is a precedent for backing off automatically.
- [The Fog of Warnings, SOUPS 2019](https://www.usenix.org/conference/soups2019/presentation/vance) (E, lab). Repeated look-alike prompts cause habituation, and people click through on autopilot. A setup that looks the same every day will be tapped through, not read.
- [Calm mood check-in, JMIR 2021](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8105761/) (E, observational, n=2600). A light check-in was shown *after* sessions, with a small, short-lived engagement gain. This is weak support for any per-session prompt.
- Profile pickers (O/anecdotal). Plex, Vimeo and Apple TV offer "remember my profile" or "choose on wake" switches. Netflix users complain about picking a profile every time even as the only user. No hard data was found.
- Gap: no published data on session-start mode pickers in games or meditation apps, and none testing "don't show again" checkboxes directly.

**Synthesis.**
1. A setup is justified each time only if the answers really change from session to session. Otherwise it is friction, and habituation makes it worse over time (E).
2. Every guideline says: skippable, defaults, never right after another setup, and preferences editable in place (O, consistent across Apple, Google and NN/g).
3. Backing off automatically after repeated skips is an established pattern (Chrome). An explicit "never again" is fine if it can be reversed from the same place.

## C. Options for Trubbo

**Option 1: Fold into onboarding once, then a quiet Home control (no recurring setup).**
- **When it appears:** on first launch, the setup screens become the last pages of the same onboarding, under one progress row. It is one flow, not two. Existing players see the setup once more after updating, with Skip.
- **Afterwards:** it never returns. Home's "How you play" card, which already exists and is already tappable, becomes the visible current choice, e.g. "Classic · Timed · Audio on". The player changes it only when the situation changes.
- **Skip:** Skip keeps the defaults and does not ask again (Apple HIG). "Never again" is not needed.
- **Effort:** small to medium. It means moving the screens into the onboarding container, removing the gate's away/new-day triggers, and adding Skip and Next.
- **Risk:** players never notice that kids or timed modes exist. Mitigate with a contextual hint on Home after the 2nd or 3rd game, and by tracking `home_play_settings_opened`. It also drops the founder's "learn the options by being asked" intent after day 1.

**Option 2: Delay, then back off (recommended).**
- **When it appears:** not on the first launch. The first session goes straight from the onboarding to Home with defaults. The setup first appears on the first *return* (the 2nd session). That is when a player who now knows the app benefits from seeing the modes, and it avoids two flows in a row.
- **Afterwards:** it is preselected with the last choices, so one tap on "Start" or "Next" confirms. Every return gets a Skip at the top right.
- **Back-off:**
  - Two skips in a row: ask once whether to stop showing it, with "Keep showing / Don't show again".
  - Never-again players see only the Home card.
  - Players who keep finishing it but always pick the same thing drop to once every 7 days (automatic quieting, as in Chrome).
- **Undo:** a switch in the "How you play" sheet, "Ask before playing", turns it back on.
- **Effort:** medium. It needs the gate rules and counters, preselection, the Skip / Next / "don't show again" sheet, the sheet switch, and the analytics (skip, changed_vs_last).
- **Risk:** more rules to test, and still some daily friction for the players who keep it on. It keeps the founder's per-situation intent for those who value it.

**Option 3: Today's rule, softened.**
- It keeps the 2 h / new day return. The changes:
  - Skip at the top right;
  - picks preselected;
  - no setup on the first launch, so it appears from the first return.
- **Effort:** small.
- **Risk:** it is still a daily interruption for everyone. Habituation means people tap through, and the founder's own complaint stays partly true.

**Pick: Option 2,** shipped in two steps. Step 1 (small) now: no setup right after the onboarding; Skip and Next; preselected last choices. Step 2: the back-off and the "Ask before playing" switch.
- Reasons, in plain words: it removes the double onboarding the founder dislikes, and it lets people who know what they want skip forever. It keeps the "in the car today, with kids tomorrow" check for those who use it.
- Add `changed_vs_last` to `start_setup_completed` plus a `start_setup_skipped` event. If after a few weeks most returning players skip it or pick the same thing, move to Option 1. The data, not taste, then decides whether a recurring setup earns its place.

**Founder-only questions:**
1. Is the goal of the returning setup discovery, which is spent after once or twice, or a per-situation check? This decides between Option 1 and Option 2.
2. When the setup first appears on the 2nd session instead of right after the onboarding, is that acceptable for a player who never returns?
3. Should never-again players get the setup back automatically after a long break, e.g. 30 days, or only through the switch?
