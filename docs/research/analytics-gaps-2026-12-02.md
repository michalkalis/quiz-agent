# Analytics gaps — proposal (2026-12-02)

Founder ask (2026-12-02): add analytics wherever they are missing. This is the proposal; implementation follows it batch by batch.
Read from `origin/main` at `4a1dd6bb`. Out of scope (other workers): start setup / onboarding events and question reports.

## How the system works

- **One table:** Postgres `analytics_events` in the quiz-agent DB (`name`, `occurred_at`, `subject_id`, `session_id`, `source` server|ios, `app_version`, JSON `properties`). No third-party SDK. Sentry is for crashes only.
- **Allowlist:** `apps/quiz-agent/app/analytics/taxonomy.py`. Any event name or property key not listed is dropped before it is stored. Values are short scalars only (strings cut at 100 characters). Never free text, transcripts, names or emails.
- **Server events** (`AnalyticsRecorder.emit`, fire-and-forget) cover what the API sees: quiz start, grade and finish, quota, rooms, shares, store webhooks. **App events** (`AnalyticsEvent.swift` → `LiveAnalyticsClient`) cover only what the server cannot see. The app sends them in batches of 20, or 10 s after the first event, or when it goes to the background. A failed batch is tried twice and then dropped. Nothing is stored on the device. Every app event carries `build_channel`.
- **Readers:** ad-hoc SQL recipes in `docs/product/analytics-events.md`, the Profile stats (`app/player_stats/queries.py`) and the weekly voice-experiment job. There is no dashboard.
- **Rule:** every new feature ships its event in the same PR, and the allowlist, the doc and the Swift enum change together. The privacy label already declares Product Interaction, Performance Data and Other Diagnostic Data. There is no consent gate, and none is needed for first-party product analytics.

## Coverage by area

| Area | Has today | Gap |
|---|---|---|
| Activation, return | `app_opened` (cold / foreground), `quiz_started`, `quiz_completed` | `app_opened` has no language, so activation and D1/D7 cannot be split by market (sk / cs / en / uk) for players who never start a quiz |
| Modes, categories | `quiz_started` (`category`, `mode` single/multiplayer, `is_pack`, `age_band`), `answer_evaluated.category` | **No game kind on the server quiz rows:** daily challenge and shared-link rounds look like plain solo rounds (`entry_point` says `home`). The kind exists only in `question_reports.py:86` `_game_kind` |
| Testers vs store | `build_channel` on app events | **Server events have no `build_channel`.** Only `app_version` separates them, and TestFlight and store builds share version numbers |
| Voice vs tap | `answer_submitted.input_mode`, `answer_evaluated.route`, voice failure events | Covered |
| Where players quit | `quiz_abandoned` (reason, question), completed without abandon = killed/backgrounded (derivable) | Covered, except why a round ended on an **error screen**: no event says which error was shown |
| Daily challenge | `daily_crew_viewed`, `quiz_shared kind=daily` | Starts and finishes cannot be told apart from solo (fixed by `game_kind`) |
| Together | `together_opened`, `room_created/joined/started/finished/closed`, rematch, settings | **Failed joins** (game gone, full, offline) are invisible: the funnel lacks the step between seeing an invite and `room_joined` |
| Sharing | `quiz_shared` (new link), `shared_quiz_opened` app/web, `shared_quiz_finished`, `recap_shared`, `room_ranking_shared` (sheet opened) | **Whether the share sheet was actually sent, and through which app**, is unknown. Web fallback pages `play.html` / `join.html` link to the App Store **without a campaign token**, so installs from shared links are not attributed (the question pages already use `ct=web_<lang>_<page>`) |
| Packs | `pack_topic_checked`, `purchase_result kind=custom_pack`, `generation_orders` table, `quiz_started.is_pack` | **No top of funnel:** order screen opened → topic check → paid has no denominator |
| Paywall, purchase | `paywall_viewed` (source), `purchase_result`, `restore_result`, sign-in prompt, `store_event` | A paywall shown **without prices** (RevenueCat offerings failed) converts at zero and is invisible except in logs |
| Free allowance | `quota_hit`, `voice_quota_hit`, `voice_limit_notice_shown`, `paywall_viewed source=quota/voice_limit` | Covered |
| Errors the player sees | `voice_capture_failed`, `transcription_failed`, mic denied (via those) | **Error screen** (network, timeout, server, stalled submit) and **question audio that never played** have no event, only Sentry logs |
| Settings, language | Home switches (quick, silent, round length, family), room rules | **Settings screen changes** (voice commands, hints, auto-confirm, thinking time, auto-advance, reveal mode, sounds, quiz language) have no event |
| Notifications | none in the app (no `UNUserNotificationCenter`) | Nothing to measure |
| Website | Cloudflare cookieless page counter (views, referrers), `shared_quiz_opened source=web` | Counter cannot count clicks; App Store campaign tokens are the no-SDK way to see installs per page |

Allowlist check: every event name and property key the app sends is on the server allowlist (checked at the key level). Nothing is dropped today.

## Proposal, ranked by value

| # | Name | Side | Where (`origin/main` file:line) | Properties | Question it answers |
|---|---|---|---|---|---|
| 1 | `game_kind` on `quiz_started` + `quiz_completed` | server | `apps/quiz-agent/app/api/routes/quiz.py:281`, `apps/quiz-agent/app/quiz/flow.py:406`; move `_game_kind` from `routes/question_reports.py:86` to a shared helper | solo / daily / pack / shared / kids / together (same values as `question_reported`) | Which modes people play and finish; daily challenge reach and completion; activation by first mode |
| 2 | `build_channel` on `quiz_started` + `quiz_completed` | server | same two lines; `"testflight" if session.build_channel == "testflight" else "app_store"` (rule already in `question_reports.py:198`) | testflight / app_store | Store players' funnel without tester noise (others join via `session_id`) |
| 3 | `error_shown` | app | `apps/ios-app/Hangs/Hangs/ViewModels/QuizViewModel.swift:1800` (`setError`, after the transition is accepted) | `context` (start / submit / recording / general), `kind` (offline / timeout / server / session_lost / bad_response / other, from `AppErrorModel`), `question` (1-based) | How often a round hits an error screen, which kind, on which build; turns `quiz_abandoned reason=error_screen` into a cause |
| 4 | `language` on `app_opened` | app | `apps/ios-app/Hangs/Hangs/Utilities/AppState.swift:382` | quiz language code (sk / cs / en / uk) | Activation and D1/D7 retention per market, including people who never start a quiz |
| 5 | `share_sheet_closed` | app | `apps/ios-app/Hangs/Hangs/Utilities/ShareSheetPresenter.swift:16`: set `completionWithItemsHandler`; callers pass `content` (quiz link from `SharedQuizShareModel.swift:115`, ranking from `RoomFinalView.swift:124`; not the data or diagnostics exports) | `content` (quiz_link / ranking), `completed` (bool), `channel` (messages / whatsapp / mail / copy / other, bucketed from the activity type) | Do shares actually go out, and through which app; which content spreads |
| 6 | App Store campaign token on the share fallback pages | web | `apps/website/src/play.html:42`, `apps/website/src/join.html:42` (+ rebuild `public/`, also `public/beta/join.html:87`) | `ct=web_play`, `ct=web_join` | Installs coming from friends' quiz links and game invites (App Store Connect → Campaigns) |
| 7 | `paywall_products_missing` | app | `apps/ios-app/Hangs/Hangs/Services/StoreManager.swift:138` (offerings nil), sent once per paywall shown | `source` (as `paywall_viewed`) | Paywall views that could never convert; separates price-load failures from low conversion |
| 8 | `room_join_failed` | app | `apps/ios-app/Hangs/Hangs/ViewModels/RoomViewModel.swift:307` (`join` catch; reasons as in `RoomViewModel+Host.swift:17`) | `reason` (gone / full / offline / other), `via` (nearby / qr / link) | Lost guests in the together funnel; whether old links or full rooms are the leak |
| 9 | `read_aloud_failed` | app | `apps/ios-app/Hangs/Hangs/ViewModels/AudioDeviceState+Playback.swift:161` (question audio failed after retry) and `QuizViewModel+SpokenPrompts.swift:252` (explanation / recap) | `target` (question / explanation / recap) | How often the voice-first app goes silent, by build and audio route |
| 10 | `pack_order_opened` | app | `apps/ios-app/Hangs/Hangs/ViewModels/OrderPackViewModel.swift:275` (`prepareForPresentation`; add a `source` argument at `ContentView.swift:206`, `MyPacksView.swift:246`, `SettingsView.swift:172`) | `source` (home / my_packs / settings) | Top of the custom pack funnel: opened → `pack_topic_checked` → `purchase_result` → `generation_orders` |
| 11 | `setting_changed` | app | `apps/ios-app/Hangs/Hangs/Views/SettingsView.swift:69` (snapshot `QuizSettings` on appear, one event per changed key on disappear) + `QuizViewModel+PhoneLanguage.swift:17` | `setting` (key, e.g. `voice_commands`, `thinking_seconds`, `language`), `value` (bool / number / enum code only) | Which defaults players override, so defaults can change (e.g. voice commands off, longer think time) |

Server work for every app row: add the name and keys to `_CLIENT_EVENT_KEYS` in `taxonomy.py`, and add the event to `docs/product/analytics-events.md`.

## Batches (smallest first)

1. **Quiz funnel truth:** #1, #2, #4. No new events, 3 new properties (2 server, 1 app). Mostly server code, plus one line in the app. Unblocks "which modes" and "activation per market" right away for every live build (server side needs no app release).
2. **Errors players see:** #3, #9. 2 app events.
3. **Together and sharing:** #5, #8, #6. 2 app events plus a website link change (no event).
4. **Purchase funnel and settings:** #7, #10, #11. 3 app events.

Total: 7 new app events, 5 new properties, 1 website change. Each batch adds a test that fails without its event: a mock analytics client assert in the app, a recorder assert on the server.

## Privacy

- No new data type. All of it is product interaction or diagnostics, which the label already declares (`PrivacyInfo.xcprivacy`). No new consent and no SDK.
- `channel` (#5) is bucketed in the app into 5 fixed values. The raw activity type and the recipient are never sent.
- `setting_changed.value` stays enum, bool or number. The player name is not a setting here (`player_name_changed` already exists without a value).
- The website change is a URL parameter that Apple reads. The site stays cookieless and the privacy policy is unchanged.

## Cut (would not change a decision)

Home daily card impressions (always on Home); room invite share (SwiftUI `ShareLink` has no completion, and `room_joined.via` already shows the result); app backgrounded mid-quiz (derivable from started without finished); update-required screen (`app_opened.app_version` shows old builds); multi-category list on `quiz_started` (`answer_evaluated.category` shows what is played); expired shared links (rare, server 404s in logs).
