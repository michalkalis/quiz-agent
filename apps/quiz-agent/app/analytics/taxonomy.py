"""The analytics event allowlist (issue #51) — the single source of truth.

Every event name and every property key that may be stored is listed here; the
recorder drops anything else. That is the privacy guarantee (no transcript, no
free text, no PII can ride in on an ad-hoc key) and the taxonomy guard (no
event outside ``docs/product/analytics-events.md``). Adding an event = add it
here AND to that doc AND to the App Store privacy label if it collects a new
data type.
"""

from __future__ import annotations

# 2026-12-02: keys on both quiz funnel events. game_kind = solo | together |
# kids | daily | pack | shared (the question reports' words); build_channel =
# testflight | app_store from the session (``analytics/session_kind.py``):
# only those two, since the server cannot tell a debug build from TestFlight.
QUIZ_ROUND_PROPERTIES = frozenset({"game_kind", "build_channel"})

# Emitted by this API, where the truth lives.
SERVER_EVENTS: dict[str, frozenset[str]] = {
    # #236 family round: age_band = the round's content setting (never a
    # property of the player); repeats = it replays questions played before.
    "quiz_started": QUIZ_ROUND_PROPERTIES
    | frozenset(
        {
            "category",
            "language",
            "difficulty",
            "mode",
            "is_pack",
            "max_questions",
            "age_band",
            "repeats",
        }
    ),
    "answer_evaluated": frozenset(
        {
            "question_id",
            "result",
            "category",
            "question_type",
            "difficulty",
            "route",
            "is_regrade",
            # 263.7: the parser found no answer in the words; graded as one anyway
            "was_unclear",
            # #255.5: the player took the point for a rejected answer
            "self_accepted",
            "question_index",
            # #208.3: voice route stage durations (ms)
            "stt_ms",
            "parse_ms",
            "judge_ms",
            "feedback_tts_ms",
            # #212.2: graded in a multiplayer room
            "multiplayer",
            "room_id",
            # #236: the family round's age band
            "age_band",
        }
    ),
    "quiz_completed": QUIZ_ROUND_PROPERTIES
    | frozenset({"reason", "questions_asked", "score", "is_pack", "age_band"}),
    "quota_hit": frozenset({"stage", "questions_used", "questions_limit", "plan"}),
    # 2026-11-21: a voice answer met the spent free voice allowance; enforced =
    # it was refused (false: a build the refusal is not switched on for).
    "voice_quota_hit": frozenset(
        {"voice_answers_used", "voice_answers_limit", "enforced"}
    ),
    # #240: reason = why the voice answer was turned away (see the doc);
    # transcript_chars = its length, never the text.
    # #249.5: multiplayer + room_id when the answer came from a game together.
    "transcription_failed": frozenset(
        {
            "reason",
            "question_id",
            "transcript_chars",
            "multiplayer",
            "room_id",
            "stt_fallback",
        }
    ),
    # #212.5: game together. Under the host (created, finished) or the
    # guest (joined; via = nearby | qr | link).
    "room_created": frozenset({"room_id", "age_band"}),
    "room_joined": frozenset({"room_id", "via"}),
    "room_finished": frozenset(
        {"room_id", "reason", "players", "questions_asked", "age_band"}
    ),
    # #232.2: the host's finished custom pack became a game together.
    "room_with_pack": frozenset({"room_id"}),
    # #240.9: the first question of a game together was served (players incl.
    # the host; rematch = "play again" with the same people), and the host
    # started such a "play again" after a finished game.
    "room_started": frozenset({"room_id", "players", "rematch", "age_band"}),
    "room_rematch": frozenset({"room_id", "players"}),
    # #232: share a quiz by link. kind = round | daily | pack; opened under the
    # player who starts it (source app) or anonymously from the website's play
    # page (source web); finished once per session that recorded a result.
    "quiz_shared": frozenset({"kind", "language", "question_count"}),
    "shared_quiz_opened": frozenset({"kind", "source"}),
    "shared_quiz_finished": frozenset({"kind", "players", "questions_asked"}),
    # #220: the daily quiz on trubbo.app, always anonymous. step = opened |
    # finished | shared | store (the App Store button) | rated (a tap on "did you
    # like this question"); score only on finished, question_id + liked on rated.
    "web_daily": frozenset(
        {"step", "language", "platform", "score", "question_id", "liked"}
    ),
    # #239: the daily crew. viewed = the week's table was loaded (members =
    # people in it besides the player); removed = one person taken out.
    "daily_crew_viewed": frozenset({"members"}),
    "daily_crew_member_removed": frozenset(),
    # #255: a player reported a problem with a question. reasons = the reason
    # keys joined by commas; screen = question | result; game_kind = solo |
    # together | kids | daily | pack | shared; has_text = they wrote or said
    # something (never the text); answered = the server has their answer;
    # replaced = it replaced their earlier report of the same question.
    "question_reported": frozenset(
        {
            "question_id",
            "reasons",
            "screen",
            "game_kind",
            "has_text",
            "answered",
            "language",
            "replaced",
        }
    ),
    "store_event": frozenset(
        {"type", "product_id", "environment", "store", "period_type"}
    ),
}

# #240.9: keys every app event may carry. build_channel = app_store |
# testflight | debug, so store players are never read next to testers.
CLIENT_COMMON_PROPERTIES = frozenset({"build_channel"})

# Posted by the app — only what the server cannot observe itself. Each event
# also allows CLIENT_COMMON_PROPERTIES (merged into CLIENT_EVENTS below).
_CLIENT_EVENT_KEYS: dict[str, frozenset[str]] = {
    # 2026-12-02: language = the quiz language (sk | cs | en | uk), so
    # activation and return can be split by market.
    "app_opened": frozenset({"launch", "language"}),
    "onboarding_finished": frozenset({"outcome", "step"}),
    "quiz_context": frozenset(
        {
            "audio_route",
            "voice_commands_enabled",
            "entry_point",
            "timezone",
            # #224.8: the quick quiz was on when the quiz started
            "quick_game",
            # 2026-11-22: the quiz ran silent (the Home "No sound" switch)
            "silent_mode",
        }
    ),
    # #240.9: reason = end_quiz | end_with_results | error_screen; question =
    # the 1-based question on screen.
    "quiz_abandoned": frozenset({"questions_answered", "phase", "reason", "question"}),
    "answer_submitted": frozenset(
        {"input_mode", "question_id", "is_retry", "latency_ms"}
    ),
    "voice_capture_failed": frozenset({"reason", "question_id"}),
    # command = answer | next | repeatQuestion | again (founder 2026-11-22;
    # older builds also send start | skip | ok | stop | pause | home), phase =
    # the screen. language = the command language, path = which recognizer
    # result fired it (final | volatile-repeat | volatile-settle | alternative),
    # speech_end_ms = end of speech -> fire (absent = not seen). With
    # voice_command_window (windows per language and screen) this answers
    # whether sk / cs are recognised worse than en, per command.
    "voice_command": frozenset(
        {"command", "phase", "language", "path", "speech_end_ms"}
    ),
    # One per closed voice-command listening window, for the on-device vs
    # cloud recognizer decision: engine = speech | dictation, language = the
    # command language, screen = question | confirmation | noAnswer | error |
    # setEnd; counts (transcripts while open, matched commands, unmatched
    # finished utterances, late = results after the window closed, cut_off =
    # an utterance still in progress when the window ended) and
    # first_transcript_ms (window live -> first result; absent = none came).
    "voice_command_window": frozenset(
        {
            "engine",
            "language",
            "screen",
            "transcripts",
            "matched",
            "unmatched",
            "late",
            "cut_off",
            "first_transcript_ms",
        }
    ),
    # #237: the player turned voice commands on (source = onboarding |
    # listen_bar) and what iOS answered the speech-recognition request
    # (result = granted | denied).
    "voice_commands_turned_on": frozenset({"source", "result"}),
    "paywall_viewed": frozenset({"source"}),
    # #228.6: question_count = the custom pack size bought (10 | 30).
    "purchase_result": frozenset({"product_id", "kind", "outcome", "question_count"}),
    "restore_result": frozenset({"outcome"}),
    # #217.4: the sign-in prompt after a purchase came on screen (kind = plus |
    # credit | custom_pack), and how it closed (signed_in | dismissed).
    "sign_in_prompt_shown": frozenset({"kind"}),
    "sign_in_prompt_result": frozenset({"kind", "outcome"}),
    # #213.4: the Profile tab came on screen.
    "profile_opened": frozenset({"has_account"}),
    # #213.5: a recap story closed (how far the player got) and its share
    # sheet opened.
    "recap_viewed": frozenset({"kind", "slides_seen", "slides_total"}),
    "recap_shared": frozenset({"kind"}),
    # #216.2: the Together tab came on screen.
    "together_opened": frozenset(),
    # #232: the player changed their name in the Profile (the name friends see
    # in a game together and in a shared quiz).
    "player_name_changed": frozenset(),
    # #232: the first-launch "quiz from a friend?" paste button was used
    # (outcome = opened | not_a_link).
    "shared_quiz_pasted": frozenset({"outcome"}),
    # #233: the topic check before a custom pack order answered
    # (verdict = ok | softened | blocked | error).
    "pack_topic_checked": frozenset({"verdict"}),
    # #256: the custom pack order form opened (source = room_content, the
    # "own topic for this group" row in the together-game picker).
    "pack_order_opened": frozenset({"source"}),
    # #213.8: the host changed a rule of a game together (lobby or in game).
    "room_settings_changed": frozenset({"setting", "value", "surface"}),
    # #224.4: the host stayed on a reveal (paused) or let the game go on.
    # #249.4: phase = reading | answering | revealed (an open question pauses
    # too); same_network = the join found the guest on the host's network
    # (true | false | unknown), which set the read-aloud default.
    "room_pause_changed": frozenset({"paused", "question", "phase"}),
    "room_guest_read_aloud": frozenset({"on", "via", "same_network"}),
    # #240.9: the host's phone closed a game together (reason = finished |
    # host_left | never_started | expired), and the share sheet opened on the
    # final ranking (role = host | guest).
    "room_closed": frozenset({"reason", "players", "questions"}),
    "room_ranking_shared": frozenset({"role", "players"}),
    # #224.6: a step on the Home category deck (to = category id or "all"), and
    # the multi-category picker opening (deck_button | pill).
    "home_category_stepped": frozenset({"direction", "input", "to"}),
    "home_category_picker_opened": frozenset({"source"}),
    "result_question_opened": frozenset({"kind", "verdict"}),
    # #224.8: the quick-game switch on Home, and every skip with its mode.
    "quick_game_changed": frozenset({"enabled"}),
    # 2026-11-22: the Home "No sound" switch (silent mode).
    "silent_mode_changed": frozenset({"enabled"}),
    # TestFlight build 90 feedback (Home A1): Settings opened from the Home
    # gear, and the round length changed in the Home settings list.
    "home_settings_opened": frozenset(),
    # 2026-11-21 free tier split: the once-a-month "voice answers used up"
    # notice came on the question screen (its Plus link = paywall_viewed with
    # source voice_limit).
    "voice_limit_notice_shown": frozenset(),
    "home_round_length_changed": frozenset({"questions"}),
    "question_skipped": frozenset({"quick"}),
    # #255: the question report sheet opened from the quiz ⋯ menu (screen =
    # question | result); a sent report is the server's question_reported.
    "question_report_opened": frozenset({"screen"}),
    # #255 step 255.5: "Give me the point" tapped after a report that said the
    # answer should have counted (outcome = ok | failed | refused).
    "answer_accept_tapped": frozenset({"outcome"}),
    # #253.1: a quick game's time ran out on a question (mode = voice | silent,
    # kind = open | mcq, draft_sent = a typed answer not sent yet went out).
    # #263.7: retried = the question had its one "didn't catch that" re-ask.
    "quick_answer_timed_out": frozenset({"mode", "kind", "draft_sent", "retried"}),
    # #263.7 — beta feedback 2026-12-14: a spoken answer was not captured
    # (code = silence | not_understood | mcq_unmatched, heard_speech = the
    # voice detector heard the player, outcome = retry | sheet | timeout).
    "answer_retry": frozenset({"quick", "code", "heard_speech", "outcome"}),
    # #204.9: one per recorded answer, for the automatic voice-settings test.
    "answer_captured": frozenset(
        {
            "question_id",
            "is_retry",
            "auto_test",
            "src_neural_vad",
            "src_aec",
            "src_front_mic",
            "neural_vad",
            "aec",
            "front_mic",
            "exp_gen_neural_vad",
            "exp_gen_aec",
            "exp_gen_front_mic",
            "route_group",
            "output_route",
            "input_route",
            "stop_reason",
            "detector",
            "heard_speech",
            "speech_ms",
            "end_delay_ms",
            "duration_ms",
            "voice_processing",
            "ec_enabled",
            "aec_applicable",
            "front_mic_applicable",
            "mic_data_source",
            "mic_polar_pattern",
            "rejected_count",
            # #240.9: trigger = auto | tap | voice_command | retry | rerecord |
            # barge_in; mic_open_delay_ms = question answerable → mic open;
            # peak_db = loudest level (dBFS); mic_permission = granted |
            # denied | undetermined.
            "trigger",
            "mic_open_delay_ms",
            "peak_db",
            "mic_permission",
            # #263.9: mic_warm = the mic engine already ran when the answer
            # started being kept; prompt_to_capture_ms = end of the spoken
            # "Answer." / retry line → first kept buffer (absent without one).
            "mic_warm",
            "prompt_to_capture_ms",
        }
    ),
    # #236: the "S deťmi" mode on Home. band = the content setting
    # (kids_4_6 | kids_7_9 | kids_10_12), never a person's age; topic = the
    # family-* topic key. first_time = the band sheet on the first flip.
    "family_mode_changed": frozenset({"enabled"}),
    "family_band_selected": frozenset({"band", "first_time"}),
    "family_topic_selected": frozenset({"band", "topic"}),
    "family_topic_empty": frozenset({"band", "topic"}),
    # #242: a quiz started with a free rotating extra category (its extra-* key).
    "extra_category_quiz_started": frozenset({"category"}),
    # action = other_topic | home, on the end-of-round screen of a band round.
    "family_round_end_action": frozenset({"action"}),
    # #253: the start setup before Home. trigger = first | update | new_day |
    # manual (away on builds before 2026-12-02); who = this_phone | kids |
    # multiplayer, pace = fast | explained, sound = voice | quiet (pace and
    # sound left out when the branch skipped them); changed = an answer
    # differs from the preselected one (left out on the first launch).
    "start_setup_shown": frozenset({"trigger"}),
    "start_setup_completed": frozenset({"who", "pace", "sound", "changed"}),
    # step = who | age | pace | sound.
    "start_setup_skipped": frozenset({"step"}),
    "start_setup_step_viewed": frozenset({"step"}),
    # source = never_again | same_choices (home_switch was a preview-only
    # Home switch, removed before release, founder 2026-12-03).
    "start_setup_auto_show_changed": frozenset({"enabled", "source"}),
    # #253: the microphone asked for when needed, not on the first launch.
    # source = setup | quiz_start.
    "mic_permission_asked": frozenset({"source", "granted"}),
    # #257.4: the explanation before the permissions when "Voice" is turned on
    # at Home; outcome = shown | continued | not_now. (mic_permission_asked and
    # voice_commands_turned_on carry source = home_voice for the answers.)
    "home_voice_explanation": frozenset({"outcome"}),
    # #253: the Home "How you play" card opened its sheet.
    "home_play_settings_opened": frozenset(),
    # #257.5: a quiz started by saying "start" on Home.
    "home_voice_start": frozenset(),
    # Analytics audit batch 2 (2026-12-02): failures the player sees.
    # context = start | submit | recording | general; kind = offline | timeout
    # | server | session_lost | bad_response | other; question = 1-based.
    "error_shown": frozenset({"context", "kind", "question"}),
    # target = question | explanation | recap | sound.
    "read_aloud_failed": frozenset({"target"}),
    # #267: the clip of a sound question played on its own; screen = question
    # | result.
    "sound_clip_played": frozenset({"screen"}),
    # #267: a sound question nobody could hear was swapped for the next one.
    "sound_question_replaced": frozenset(),
    # reason = gone | full | offline | other; via = nearby | qr | link.
    "room_join_failed": frozenset({"reason", "via"}),
    # source as paywall_viewed.
    "paywall_products_missing": frozenset({"source"}),
    # content = quiz_link | ranking; completed = sent (not cancelled); channel =
    # messages | whatsapp | mail | copy | other, only when completed.
    "share_sheet_closed": frozenset({"content", "completed", "channel"}),
    # setting = voice_commands | voice_hints | auto_confirm | thinking_seconds
    # | auto_advance | reveal_mode | recording_sounds | language; value = the new
    # bool, number or enum code, never text.
    "setting_changed": frozenset({"setting", "value"}),
    "voice_experiment_guard": frozenset(
        {"flag", "reason", "from_route", "to_route", "exp_gen"}
    ),
}

CLIENT_EVENTS: dict[str, frozenset[str]] = {
    name: keys | CLIENT_COMMON_PROPERTIES for name, keys in _CLIENT_EVENT_KEYS.items()
}

# Property values are short scalars only: a long string is either a bug or free
# text that must not be stored.
MAX_STRING_LEN = 100


def clean_properties(allowed: frozenset[str], properties: dict | None) -> dict:
    """Keep allowlisted keys with scalar values; truncate strings."""
    cleaned: dict = {}
    for key, value in (properties or {}).items():
        if key not in allowed or value is None:
            continue
        if isinstance(value, str):
            cleaned[key] = value[:MAX_STRING_LEN]
        elif isinstance(value, (bool, int, float)):
            cleaned[key] = value
    return cleaned
