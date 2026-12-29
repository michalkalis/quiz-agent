# Analytics Events — Quiz Agent

> **Tool: own Postgres table `analytics_events`** (quiz-agent DB) — decision revised 2026-10-07 in issue #51 (product analytics); Sentry stays for crashes/health only.
> **Allowlist in code:** `apps/quiz-agent/app/analytics/taxonomy.py` is the source of truth — names and property keys not listed there are dropped, never stored. Change both together.
> **No PII:** no transcript or answer text, no names/emails. Identity = the anonymous/account `subject_id` (same id `daily_usage` uses). Rows are deleted on account erase.
> **Viewing:** the player journey report (#268 — deep analytics): `apps/quiz-agent/scripts/player_journey_report.py`, one private HTML page. For anything else ask Claude to query the table (recipes below).
> Founder-approved: original 10 events 2026-07-14; extra groups (money, voice & controls, usage context, first run) 2026-10-07; automatic voice-settings test (#204 task 204.9) 2026-10-14.

## Server events (emitted by the API — where the truth lives)

| Event | When | Properties |
|---|---|---|
| `quiz_started` | first question served (`routes/quiz.py` start_quiz) | `category`, `language`, `difficulty`, `mode`, `is_pack`, `max_questions`; family round (#236 — family mode „S deťmi“): `age_band` (kids_4_6 / kids_7_9 / kids_10_12, a content setting, never a property of the player), `repeats` (the round replays questions played before); from 2026-12-02 `game_kind` and `build_channel` (see below) |
| `answer_evaluated` | grade of a question: first grade (`quiz/flow.py` process_answer) and again on every re-grade of an edited answer (`quiz/resubmission.py`, `is_regrade` = true; consumers keep the latest row per `session_id` + `question_id`) | `question_id`, `result` (correct / incorrect / partially_correct / skipped …), `category`, `question_type`, `difficulty`, `route` (voice / text), `is_regrade`, `self_accepted` (true only when the player took the point for an answer that was not accepted, #255.5; sent with `is_regrade` = true, result `correct`), `question_index`; voice route stage durations in ms (#208.3): `stt_ms`, `parse_ms`, `judge_ms`, `feedback_tts_ms` (only when feedback audio was synthesized); `age_band` in a family round (#236) |
| `quiz_completed` | session → finished | `reason` (max_questions / usage_limit / no_more_questions), `questions_asked`, `score`, `is_pack`; `age_band` in a family round (#236); from 2026-12-02 `game_kind` and `build_channel` (see below) |
| `quota_hit` | the monthly limit (free 150 or Trubbo Plus 1,000) blocks a start or the next question | `stage` (start / mid_quiz), `questions_used`, `questions_limit`, `plan` (plus / free) |
| `voice_quota_hit` | a voice answer meets the spent free voice allowance (2026-11-21: 30 of the free 150 questions a month may be answered by voice; free plan without pack credits only), before it is transcribed | `voice_answers_used`, `voice_answers_limit`, `enforced` (true = refused with 429 `voice_limit_reached`; false = a build without the `voice-allowance` capability while the `voice_limit_old_builds` switch is off, so it was counted and let through) |
| `transcription_failed` | server turns a voice answer away (the player is asked to say it again or gets an error) | `reason` (#240; rows written before it say no_speech whatever happened): empty_transcript (nothing recognised) / too_short (shorter than 2 characters, 1 for an MCQ option) / no_speech_prob / low_confidence / hallucination (a known filler such as "thank you") / no_answer (speech, but no answer in it) / stt_error (the recogniser failed) / daily_cap (a per-account daily cap refused it before transcription) / voice_limit (the free voice allowance is spent, refused before transcription, from 2026-11-21); `transcript_chars` (length of the recognised text, never the text; absent for stt_error, daily_cap and voice_limit), `question_id`; `multiplayer` = true + `room_id` for a spoken answer in a game together (#249.5) |
| `room_created` | a host turns an idle session into a game together (#212.5); not on a retried create | `room_id`; `age_band` for a kids topic (#257, the content setting, never a property of the player) |
| `room_joined` | a guest joins a game for the first time (#212.5), under the guest; a rejoin (name change) is not counted | `room_id`, `via` (nearby = the Wi-Fi list / qr = scanned code / link = shared link, also builds that do not send it) |
| `room_finished` | a game together ends (#212.5), under the host, next to its `quiz_completed` | `room_id`, `reason`, `players` (incl. host), `questions_asked`; `age_band` for a kids topic (#257) |
| `room_with_pack` | a host's finished custom pack becomes a game together (#232.2), next to its `room_created` | `room_id` |
| `room_started` | the first question of a game together is served (#240.9), under the host, next to its `quiz_started` | `room_id`, `players` (incl. host), `rematch` (a "play again" game); `age_band` for a kids topic (#257) |
| `room_rematch` | the host starts "play again" after a finished game (#240.9): the same room moves to a new session with everyone in it; no new `room_created` | `room_id`, `players` (carried over, incl. host) |
| `quiz_shared` | a player creates a "play my quiz" link (#232); not when the same session or pack is shared again (same link back) | `kind` (round / daily / pack), `language`, `question_count` |
| `shared_quiz_opened` | a shared-quiz link is opened: in the app when the player starts it (under that player), or on the website's play page (anonymous) | `kind`, `source` (app / web) |
| `shared_quiz_finished` | a session started from a shared link finishes and records a result (#232); once per session, under the player (or host of a game together) | `kind`, `players` (results recorded), `questions_asked` |
| `web_daily` | a step in the daily quiz on trubbo.app (#220 — App Store marketing (ASO)), always anonymous: no visitor id, so steps cannot be joined into one person; a reload before the first answer counts as opened again | `step` (opened / finished / shared / store = the App Store button / rated = a tap on "did you like this question"), `language` (sk / cs), `platform` (ios / other), `score` (0 to 5, finished only), `question_id` and `liked` (true / false; rated only) |
| `daily_crew_viewed` | the week's crew table loads at the end of the daily challenge (#239) | `members` (people besides the player; 0 = no crew yet) |
| `daily_crew_member_removed` | the player takes one person out of their daily crew (#239) | none |
| `question_reported` | a player reports a problem with a question (#255 — question report); a new or changed report, never a resent copy | `question_id`, `reasons` (reason keys joined by commas; empty when the player only flagged the question), `screen` (question / result), `game_kind` (solo / together / kids / daily / pack / shared), `has_text`, `answered`, `language`, `replaced` (it replaced their earlier report of that question). Never the text |
| `store_event` | every RevenueCat webhook (purchase, renewal, cancellation, expiration, refund …) | `type`, `product_id`, `environment`, `store`, `period_type` |

`game_kind` and `build_channel` on `quiz_started` / `quiz_completed` (2026-12-02; rows before have neither):
- `game_kind` = together / daily / kids / pack / shared / solo, the first that fits in that order (the same words as `question_reported`, one helper: `app/analytics/session_kind.py`). A shared daily is daily, a pack shared by a friend is pack.
- `build_channel` = testflight / app_store, from the session: testflight only when the app opened it with the exact `X-Build-Channel: testflight` header (TestFlight installs and debug builds), app_store otherwise, the App Store variant included. The server cannot tell debug from TestFlight, so it never says debug; to drop debug runs, join the session's `quiz_context` row, whose app-side `build_channel` can. No other server event carries a channel: it would have to guess.

## App events (posted to `POST /api/v1/analytics/events` — only what the server cannot see)

Every app event also carries `build_channel` (app_store / testflight / debug, from #240.9): the App Store variant counts as app_store whatever its receipt says, so store players are never mixed with testers.

| Event | When | Properties |
|---|---|---|
| `app_opened` | app launch / return to foreground | `launch` (cold / foreground), `language` (quiz language: sk / cs / en / uk; allowed from 2026-12-02, sent by app builds after that) |
| `onboarding_finished` | builds before #253 only (the start setup replaced the onboarding; see `start_setup_*`): onboarding completed or skipped (replay from Settings emits again) | `outcome` (from #237, Microphone → Voice commands: commands_on / commands_later / mic_denied / mic_later; mic_granted / skipped on older builds), `step` |
| `quiz_context` | right after a quiz starts | `audio_route` (carplay / bluetooth / speaker / headphones / …), `voice_commands_enabled`, `entry_point`, `timezone` (IANA id, e.g. Europe/Bratislava; local time of day from UTC `occurred_at`), `quick_game` (the Home quick-game switch was on, #224.8; absent on older builds), `silent_mode` (the quiz ran without sound: the Home "No sound" switch, 2026-11-22; absent on older builds) |
| `quiz_abandoned` | quiz ended by the player before finishing | `questions_answered`, `phase`; from #240.9 `reason` (end_quiz = ✕ then End quiz / end_with_results = ✕ then End & See Results / error_screen = Go Home from a round's error screen) and `question` (1-based question on screen) |
| `answer_submitted` | player submits an answer | `input_mode` (voice / tap / typed), `question_id`, `is_retry`, `latency_ms` (ms from when the player could answer to speech onset or tap/submit, pauses excluded; left out on retries or when unknown) |
| `voice_capture_failed` | on-device capture fails (server rejections are `transcription_failed`) | `reason` (too_short / empty_transcript / stt_timeout / stt_commit_failed / recorder_failed / mic_denied: the microphone is refused in iOS Settings and nothing was recorded, from #240; silent: build 90 only, #240.9 rolled back: the phone measured silence and nothing was uploaded), `question_id` |
| `voice_command` | a voice command is recognised | `command` (answer / next / repeatQuestion / again since 2026-11-22; older builds also start / skip / ok / stop / pause / home), `phase` (the screen), `language` (sk / cs / en / uk), `path` (final / volatile-repeat / volatile-settle / alternative), `speech_end_ms` (end of speech → fire; absent when not seen) |
| `voice_command_window` | a voice-command listening window closes (one per window; re-arming on the same screen is the same window) | `engine` (speech / dictation), `language` (command language: sk / cs / en / uk), `screen` (question / confirmation / noAnswer / error / setEnd), `transcripts` (recognizer results while the window was open), `matched` (commands that fired), `unmatched` (finished utterances that were no command; a new answer on the answer sheet is not counted), `late` (results that arrived after the window closed; speech heard during an answer recording is not counted), `cut_off` (an utterance still in progress, results but no final yet, when the window ended by the listener stopping or an answer recording taking the mic: a command said just before the window closed), `first_transcript_ms` (listener live → first result; absent when none came). Counts only, never what was heard |
| `voice_commands_turned_on` | the player turned voice commands on (#237; speech recognition is asked only then) | `source` (onboarding / listen_bar / home_voice = "Voice" turned on at Home, #257.4), `result` (granted / denied: what iOS answered) |
| `paywall_viewed` | paywall shown | `source` (quota / home (builds ≤ 81) / profile (#216.3, the plan card moved there) / settings / completion / voice_limit (2026-11-21: the Plus link in the voice limit notice)) |
| `purchase_result` | purchase attempt ends | `product_id`, `kind` (subscription / credits / custom_pack), `outcome` (success / cancelled / failed / pending), `question_count` (custom_pack only, from #228.6: the size bought, 10 or 30) |
| `restore_result` | restore purchases ends | `outcome` |
| `sign_in_prompt_shown` | the sign-in prompt after a purchase comes on screen (#217.4), for a signed-out buyer, at most twice ever | `kind` (plus / credit / custom_pack) |
| `sign_in_prompt_result` | that prompt closes (#217.4) | `kind`, `outcome` (signed_in / dismissed; a swipe down is dismissed) |
| `profile_opened` | the Profile tab comes on screen (#213.4) | `has_account` (signed in with Apple) |
| `recap_viewed` | a recap story closes (#213.5); builds ≤ 81 only, #216.3 replaced the story with a Profile card | `kind` (first / month / year), `slides_seen` (furthest slide reached), `slides_total` |
| `recap_shared` | the share sheet opens on the recap's last slide (#213.5) or, from #216.3, on the Profile's recap card; whether the player then posts it is not known | `kind` |
| `together_opened` | the Together tab comes on screen (#216.2); with `room_created` / `room_joined` it shows how many who look at the tab go on to play | — |
| `pack_topic_checked` | the topic check before a custom pack order answered (#233); one per check sent to the server | `verdict` (ok / softened / blocked / error; error = the check failed and the order went on) |
| `pack_order_opened` | the custom pack order form opened (#256 — differentiation from AI assistants) | `source` (room_content = the row in the together-game picker) |
| `family_mode_changed` | the "Kvíz / S deťmi" switch on Home was flipped (#236) | `enabled` (true / false) |
| `family_band_selected` | an age band was chosen in the "S deťmi" mode (#236); the band is a content setting, never a person's age | `band` (kids_4_6 / kids_7_9 / kids_10_12), `first_time` (the sheet on the first flip) |
| `family_topic_selected` | a topic card was chosen in the "S deťmi" mode (#236) | `band`, `topic` (family-* key) |
| `family_topic_empty` | a round could not start because the topic had no questions; Home hid the topic (#236) | `band`, `topic` |
| `extra_category_quiz_started` | a quiz started with a free rotating extra category selected, one per key (#242 — free extra categories on rotation) | `category` (the `extra-*` key) |
| `family_round_end_action` | what the player tapped at the end of a round with kids (#236) | `action` (other_topic / home) |
| `shared_quiz_pasted` | the first-launch "quiz from a friend?" paste button was used (#232) | `outcome` (opened / not_a_link) |
| `room_settings_changed` | the host of a game together changed a rule and the server accepted it (#213.8); one per change | `setting` (reveal_mode / thinking_seconds / reads_aloud), `value` (question / round, 15 / 30 / 45 / 60, true / false), `surface` (lobby / in_game) |
| `room_guest_read_aloud` | a guest of a game together switched reading aloud on their own phone on or off (#230.2; from #249.4 with the speaker in the top bar) | `on` (true / false), `via` (nearby / qr / link), `same_network` (true / false / unknown: the join found the guest on the host's network; off by default when true, from #249.4) |
| `room_pause_changed` | the host of a game together paused or resumed (#224.4: a reveal; #249.4: also an open question, whose time stops for everyone); the server accepted it | `paused` (true / false), `question` (number), `phase` (reading / answering / revealed, from #249.4) |
| `room_closed` | the host's phone leaves a game together (#240.9), once per game | `reason` (finished = left after the ranking / host_left = left mid-game / never_started = left the lobby / expired = the room was gone), `players` (incl. host), `questions` (served so far) |
| `room_ranking_shared` | the share sheet opens on the final ranking of a game together (#240.9); whether the player then posts it is not known | `role` (host / guest), `players` |
| `home_category_stepped` | a step on the Home category deck (#224.6): one per tap or VoiceOver adjust | `direction` (next / previous), `input` (tap / voiceover), `to` (category id, or `all`) |
| `home_category_picker_opened` | the multi-category picker opened on Home (#224.6) | `source` (deck_button / pill) |
| `result_question_opened` | the result's "Show question" sheet opened (TF build 90, C1) | `kind` (open / mcq), `verdict` (correct / incorrect / skipped) |
| `quick_game_changed` | the Home "Quick quiz" switch flipped (#224.8) | `enabled` |
| `silent_mode_changed` | the Home "No sound" switch flipped (silent mode, 2026-11-22) | `enabled` |
| `home_settings_opened` | Settings opened from the gear at the top of Home (TestFlight build 90 feedback) | none |
| `voice_limit_notice_shown` | the free voice answers are used up and the question screen says so (2026-11-21 free tier split), at most once a month per phone; the quiz goes on by typing and tapping | none |
| `home_round_length_changed` | the round length changed in the Home settings list (TestFlight build 90 feedback) | `questions` (5 / 8 / 10 / 15) |
| `start_setup_shown` | Older builds only (the start setup was removed in #257.6): the start setup came up before Home (#253). Since 2026-12-02: on the first launch it is the onboarding; later at most on the first open of a new day while it still comes by itself; never over a friend's link, a game invite, a running quiz or CarPlay | `trigger` (first / update = onboarded before the setup existed / new_day / manual = "Replay intro"; away on older builds) |
| `start_setup_completed` | Older builds only (the start setup was removed in #257.6): the start setup finished (#253) | `who` (this_phone / kids / multiplayer), `pace` (fast / explained; absent for kids and multiplayer), `sound` (voice / quiet; absent for multiplayer), `changed` (an answer differs from the preselected one; absent on the first launch) |
| `start_setup_skipped` | Older builds only (the start setup was removed in #257.6): "Skip" left the start setup (#253, 2026-12-02) | `step` (who / age / pace / sound) |
| `start_setup_step_viewed` | Older builds only (the start setup was removed in #257.6): a question of the start setup came on screen (#253) | `step` |
| `start_setup_auto_show_changed` | Older builds only (the start setup was removed in #257.6): the setup stopped coming by itself (#253; there is no setting to turn it back on, founder 2026-12-03) | `enabled` (always false), `source` (never_again = "Don't show this again?" yes / same_choices = the same answers twice in a row) |
| `mic_permission_asked` | iOS asked for the microphone when needed (#253: no longer on the first launch; always after the app's own explanation, founder 2026-12-03) | `source` (setup = "Audio mode: on", older builds / quiz_start = the first voice quiz / home_voice = "Voice" turned on at Home, #257.4), `granted` |
| `home_voice_explanation` | #257.4: the app's own explanation before the microphone / speech-recognition prompts, when "Voice" is turned on at Home | `outcome` (shown / continued / not_now; a swiped-away sheet counts as not_now) |
| `home_play_settings_opened` | the Home "How you play" card opened its sheet (#253) | none |
| `home_voice_start` | #257.5: a quiz started by saying "start" on Home (a tap does not send it) | none |
| `error_shown` | an error screen came up in a round (analytics audit 2026-12-02); with `quiz_abandoned` reason = error_screen it turns an abandon into a cause | `context` (start / submit / recording / general), `kind` (offline / timeout / server / session_lost / bad_response / other), `question` (1-based) |
| `read_aloud_failed` | a read-aloud went silent: the question audio failed after its retry, or an explanation / recap / sound clip could not be fetched | `target` (question / explanation / recap / sound) |
| `sound_clip_played` | the player tapped "Play sound" and the clip of a sound question started (#267, sound questions) | `screen` (question / result) |
| `sound_question_replaced` | the audio of a sound question never loaded, so the question was skipped, not counted wrong, and the next one came (#267) | |
| `room_join_failed` | a guest could not join a game together | `reason` (gone = 404 / full = 409 full or over / offline / other), `via` (nearby / qr / link) |
| `paywall_products_missing` | the paywall was open and the store returned no products (once per paywall shown); separates price-load failures from low conversion | `source` (as `paywall_viewed`) |
| `share_sheet_closed` | the system share sheet closed on a quiz link or the room ranking picture (analytics audit 2026-12-02); the data and diagnostics exports are not tracked | `content` (quiz_link / ranking), `completed` (sent, not cancelled), `channel` (messages / whatsapp / mail / copy / other, only when completed; the raw activity type and recipient are never sent) |
| `setting_changed` | a player changed a setting: sent when the Settings screen closes, one per changed setting; `language` is sent when the quiz language is picked (Settings or Home) | `setting` (voice_commands / voice_hints / auto_confirm / thinking_seconds / auto_advance / reveal_mode / recording_sounds / language), `value` (new bool, number or enum code; never text) |
| `question_skipped` | a question skipped by button or voice, the skip request accepted for sending (#224.8) | `quick` (the quick quiz was on) |
| `question_report_opened` | the report sheet opened from the quiz ⋯ menu (#255 — question report); compare with the server's `question_reported` for opened vs sent | `screen` (question / result) |
| `answer_accept_tapped` | "Give me the point" tapped on the result screen after a report with the reason "my answer should have counted" (#255 — question report); one per tap | `outcome` (ok = the server gave the point / failed = the call failed, the button stays for a retry / refused = the server said the point cannot be given) |
| `quick_answer_timed_out` | the quick game's time ran out on a question (#253.1): by voice the think and answer windows ended without an answer, silent 5 s (multiple choice) / 15 s (typed) from the question; the question counts as wrong unless a typed answer went out | `mode` (voice / silent), `kind` (open / mcq), `draft_sent` (a typed answer not sent yet was sent at the deadline) |
| `answer_captured` | every recorded voice answer (#204.9 voice-settings test) | `question_id`, `is_retry`; test: `auto_test`, `src_neural_vad` / `src_aec` / `src_front_mic` (auto = set by the server's coin, manual = the player's switch), effective `neural_vad` / `aec` / `front_mic`, `exp_gen_neural_vad` / `exp_gen_aec` / `exp_gen_front_mic` (test generation, auto only); route: `route_group` (bt_car / other), `output_route`, `input_route`; capture: `stop_reason` (vad / noSpeechWindow / cap / manual), `detector`, `heard_speech`, `speech_ms`, `end_delay_ms`, `duration_ms`; mic: `voice_processing`, `ec_enabled`, `aec_applicable`, `front_mic_applicable`, `mic_data_source`, `mic_polar_pattern`; `rejected_count` (transcripts already rejected for this question); from #240.9: `trigger` (auto = the app opened the mic after the think time / tap / voice_command / retry = after a server rejection / rerecord / barge_in), `mic_open_delay_ms` (from the question becoming answerable, its read-out over, to the mic opening; pauses cut out; absent when unknown), `peak_db` (loudest level the detector measured, dBFS), `mic_permission` (granted / denied / undetermined); from #263.9: `mic_warm` (the mic engine was already running when the answer started being kept), `prompt_to_capture_ms` (end of the spoken "Answer." / retry line to the first kept buffer; absent when no line preceded the mic) |
| `voice_experiment_guard` | the app switched echo cancellation off mid-round because the sound left the car (#204.9) | `flag` (aec), `reason` (output_route_changed), `from_route`, `to_route`, `exp_gen` |

## Already in other tables — query there, don't duplicate

- Custom pack orders and delivery: `generation_orders` (status, created/delivered timestamps, `difficulty`, and from #236 `audience`: who the pack is written for, adults / kids_4_6 / kids_7_9 / kids_10_12; NULL = a build before the choice, an adult pack). `audience` is a content setting on the order, never a property of the player: no age is stored anywhere.
- Question ratings / flags: `question_ratings`. In-app feedback: `feedback`.
- Questions per subject per day: `daily_usage`.

## Metric recipes (SQL against `analytics_events`)

| Metric | Derivation |
|---|---|
| Completion rate | sessions with `quiz_completed` (reason ≠ usage_limit) ÷ sessions with `quiz_started`, per day |
| Abandon rate | `quiz_abandoned` sessions ÷ `quiz_started` sessions |
| Wrong-answer rate | `answer_evaluated` result = incorrect ÷ all graded (exclude skipped), sliced by category / question_type / difficulty |
| Voice first-try capture | per (session_id, question_id) with a voice attempt: first try succeeded = no `voice_capture_failed` / `transcription_failed` for that pair AND its `answer_submitted` voice row has is_retry = false. (A server-rejected upload also logs `answer_submitted`, so never use that event alone as the success count.) |
| Skip rate | `answer_evaluated` result = skipped ÷ all |
| DAU / retention | distinct `subject_id` per day on `app_opened` (D1/D7/D30 cohorts by first `app_opened`) |
| Modes played and finished | `quiz_started` / `quiz_completed` by `game_kind` (SQL below); rows before 2026-12-02 have no `game_kind` |
| Store players only | `quiz_started` / `quiz_completed` with `build_channel` = app_store (SQL below) |
| Activation and return per market | `app_opened` by `language` (SQL below); builds that do not send it yet show as NULL |
| Paywall conversion | `purchase_result` outcome = success ÷ `paywall_viewed`, by `source` |
| Quota pressure | `quota_hit` per subject per month; share followed by `paywall_viewed` / purchase |
| Usage context | `quiz_context.audio_route` mix (car vs. home vs. party) |
| Voice command usage | `voice_command` counts by `command` |
| Recognition per language | `voice_command` counts by `command` × `language`, divided by `voice_command_window` counts by `language` × `screen` (a window = one listening stretch on that screen); latency = `speech_end_ms` by `command` × `language` |
| Voice command recognition (on-device vs cloud for sk / cs / uk) | per `language` × `engine` from `voice_command_window`: deaf windows = share with `transcripts` = 0; miss rate = Σ`unmatched` ÷ (Σ`matched` + Σ`unmatched`); late = Σ`late` ÷ windows; cut off at close = Σ`cut_off` ÷ windows; latency = p50 / p90 of `first_transcript_ms` |
| Child-band pack share (#236) | `generation_orders` with `audience` LIKE 'kids_%' ÷ orders with `audience` NOT NULL (builds that offer the choice), by band; not in `analytics_events` |
| Game together (#212.5, verdict 4 weeks after the switch goes on) | games = `room_created`; played = `room_finished` with `players` ≥ 2; joins by `room_joined.via` (many games without guests or mostly link joins = guests cannot find the game, see 212.6); new player = a `room_joined` guest whose first `app_opened` is at most 24 h before the join; later solo game = a `quiz_started` by that guest after the join (a guest never starts a session inside a game) |
| Voice-settings test (#204.9) | per setting × `route_group`, answers where the coin decided it: bad capture = `stop_reason` = cap OR `heard_speech` = false OR rejected (a later `answer_captured` of the same session + question has a higher `rejected_count`); compare the rate between the ON and OFF arms. The weekly job (`POST /api/v1/admin/voice-experiment/evaluate`) does this; SQL below for ad-hoc checks |

Bad-capture rate per arm, here neural VAD on the car / Bluetooth route, generation 1. For `aec` / `front_mic` swap the flag keys and add `AND (c.p->>'aec_applicable')::boolean` (or `front_mic_applicable`):

```sql
WITH cap AS (
  SELECT session_id, occurred_at, properties AS p
  FROM analytics_events WHERE name = 'answer_captured'
), arm AS (
  SELECT (c.p->>'neural_vad')::boolean AS arm_on,
         (c.p->>'stop_reason' = 'cap'
          OR c.p->>'heard_speech' = 'false'
          OR EXISTS (SELECT 1 FROM cap l
                     WHERE l.session_id = c.session_id
                       AND l.p->>'question_id' = c.p->>'question_id'
                       AND l.occurred_at > c.occurred_at
                       AND COALESCE((l.p->>'rejected_count')::int, 0)
                         > COALESCE((c.p->>'rejected_count')::int, 0))) AS bad
  FROM cap c
  WHERE c.p->>'src_neural_vad' = 'auto'
    AND (c.p->>'exp_gen_neural_vad')::int = 1
    AND c.p->>'route_group' = 'bt_car'
)
SELECT arm_on, count(*) AS n, count(*) FILTER (WHERE bad) AS bad,
       round(avg(bad::int), 3) AS bad_rate
FROM arm GROUP BY arm_on;
```

Which modes people start and finish (daily challenge reach and completion included), store players only, last 30 days:

```sql
SELECT s.properties->>'game_kind' AS game_kind,
       count(*) AS started,
       count(c.session_id) AS finished,
       round(count(c.session_id)::numeric / count(*), 3) AS finish_rate
FROM analytics_events s
LEFT JOIN analytics_events c
  ON c.name = 'quiz_completed' AND c.session_id = s.session_id
 AND c.properties->>'reason' <> 'usage_limit'
WHERE s.name = 'quiz_started'
  AND s.properties ? 'game_kind'
  AND s.properties->>'build_channel' = 'app_store'
  AND s.occurred_at > now() - interval '30 days'
GROUP BY 1 ORDER BY started DESC;
```

The store funnel without testers: completion rate per day, App Store sessions only:

```sql
SELECT date_trunc('day', s.occurred_at) AS day,
       count(*) AS started,
       count(c.session_id) AS finished
FROM analytics_events s
LEFT JOIN analytics_events c
  ON c.name = 'quiz_completed' AND c.session_id = s.session_id
WHERE s.name = 'quiz_started'
  AND s.properties->>'build_channel' = 'app_store'
GROUP BY 1 ORDER BY 1;
```

Activation and D1 return per market: players by the language of their first `app_opened`, and how many started a quiz and came back the next day:

```sql
WITH first_open AS (
  SELECT DISTINCT ON (subject_id) subject_id, occurred_at,
         properties->>'language' AS language
  FROM analytics_events
  WHERE name = 'app_opened' AND properties ? 'language'
  ORDER BY subject_id, occurred_at
)
SELECT f.language,
       count(*) AS players,
       count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM analytics_events q
         WHERE q.name = 'quiz_started' AND q.subject_id = f.subject_id)) AS started_a_quiz,
       count(*) FILTER (WHERE EXISTS (
         SELECT 1 FROM analytics_events o
         WHERE o.name = 'app_opened' AND o.subject_id = f.subject_id
           AND o.occurred_at::date = f.occurred_at::date + 1)) AS back_on_day_1
FROM first_open f
GROUP BY 1 ORDER BY players DESC;
```

Always filter `app_version` / `environment` when sandbox or TestFlight noise matters.
