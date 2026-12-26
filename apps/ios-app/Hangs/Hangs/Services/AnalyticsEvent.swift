//
//  AnalyticsEvent.swift
//  Hangs
//
//  #51: the client-only product analytics events — only what the server
//  cannot observe itself. Names and property keys mirror the backend allowlist
//  (`apps/quiz-agent/app/analytics/taxonomy.py`, CLIENT_EVENTS) and
//  `docs/product/analytics-events.md`; the server drops anything else. Values
//  are short scalars only: never transcript or answer text, never a device
//  identifier.
//

import AVFAudio
import Foundation

enum AnalyticsEvent: Equatable {
    /// `language` = the app's language (the quiz language; the interface follows it).
    case appOpened(launch: AppLaunchKind, language: String? = nil)
    /// `timezone` is the IANA identifier: `occurred_at` is UTC, so the local
    /// time of day a player plays at needs it (#213.1).
    /// `silentMode` (founder 2026-11-22): the quiz ran without any sound.
    case quizContext(audioRoute: AudioRouteKind, voiceCommandsEnabled: Bool, entryPoint: QuizEntryPoint, timezone: String, quickGame: Bool = false, silentMode: Bool = false)
    /// #240.9: `reason` = how the round was left, `question` = the 1-based
    /// question on screen.
    case quizAbandoned(questionsAnswered: Int, phase: String, reason: QuizLeaveReason, question: Int)
    /// `latencyMs` (#213.1): time to start answering; nil = unknown, key left out.
    case answerSubmitted(inputMode: AnswerInputMode, questionId: String?, isRetry: Bool, latencyMs: Int? = nil)
    case voiceCaptureFailed(reason: VoiceCaptureFailure, questionId: String?)
    /// #204.9: one recorded answer and the voice settings it ran with.
    case answerCaptured(AnswerCapturedReport)
    /// #204.9: the app turned an experiment arm off on this device.
    case voiceExperimentGuard(flag: VoiceExperimentFlag, fromRoute: String, toRoute: String, expGen: Int)
    /// A command fired. `language` = the command language (sk / cs / en / uk);
    /// `path` = which result fired it (final, volatile-repeat, volatile-settle,
    /// alternative); `speechEndMs` = end of speech → fire, nil when no end of
    /// speech was seen. Founder 2026-11-22: with `voice_command_window`, this
    /// answers whether sk and cs are recognised worse than en, per command.
    case voiceCommand(command: VoiceCommand, phase: String, language: String? = nil, path: String? = nil, speechEndMs: Int? = nil)
    /// One closed listening window of the command recognizer.
    case voiceCommandWindow(CommandWindowReport)
    /// #237: the player turned voice commands on — where, and what iOS
    /// answered the speech-recognition request.
    case voiceCommandsTurnedOn(source: VoiceCommandsSource, result: VoiceCommandsPermissionResult)
    case paywallViewed(source: PaywallSource)
    /// `questionCount`: the custom pack's size (#228.6); nil for every other kind.
    case purchaseResult(productId: String, kind: PurchaseKind, outcome: PurchaseResultOutcome, questionCount: Int? = nil)
    case restoreResult(outcome: RestoreOutcome)
    /// #217.4: the sign-in prompt after a purchase came on screen, and how it closed.
    case signInPromptShown(kind: SignInPromptKind)
    case signInPromptResult(kind: SignInPromptKind, outcome: SignInPromptOutcome)
    /// #213.4: the Profile tab came on screen.
    case profileOpened(hasAccount: Bool)
    /// #213.5: the share sheet opened on the recap (#216.3: on its Profile card).
    case recapShared(kind: String)
    /// #216.2: the Together tab came on screen. #257.8: now Home's Multiplayer sheet opened
    /// (from the button or the nearby-game notice; the backend takes no property here).
    case togetherOpened
    /// #232: the player changed their name in the Profile.
    case playerNameChanged
    /// #213.8: the host changed a rule of a game together; `value` as sent
    /// ("round", "45", "true").
    /// #224.4: the host stayed on a reveal (paused) or let the game go on.
    /// #249.4: `phase` = reading, answering or revealed (an open question pauses too).
    case roomPauseChanged(paused: Bool, question: Int, phase: String)
    /// #230.2: a guest switched reading aloud on their own phone on or off; `via` is nearby, qr or link.
    /// #249.4: `sameNetwork` = the join found the guest on the host's network (true / false / unknown).
    case roomGuestReadAloud(on: Bool, via: String, sameNetwork: String)
    /// #240.9: the host's phone closed a game together (once per game);
    /// `questions` = the questions served so far.
    case roomClosed(reason: RoomCloseReason, players: Int, questions: Int)
    /// #240.9: the share sheet opened on the final ranking; `role` is host or guest.
    case roomRankingShared(role: String, players: Int)
    /// #224.6: the multi-category picker opened, from the deck's button or the pill.
    case homeCategoryPickerOpened(source: CategoryPickerSource)
    /// TF build 90 (C1): the result's "Show question" sheet opened.
    case resultQuestionOpened(kind: ResultQuestionKind, verdict: ResultQuestionVerdict)
    /// #224.8: the Home "Quick quiz" switch was flipped.
    case quickGameChanged(enabled: Bool)
    /// The Home "No sound" switch was flipped (founder 2026-11-22).
    case silentModeChanged(enabled: Bool)
    /// TestFlight build 90 feedback: Settings opened from the gear on Home.
    case homeSettingsOpened
    /// Free tier split (2026-11-21): the once-a-month "voice answers used up"
    /// notice came on the question screen. Its Plus link is `paywallViewed`
    /// with source `voice_limit`.
    case voiceLimitNoticeShown
    /// TestFlight build 90 feedback: the round length was changed on Home.
    case homeRoundLengthChanged(questions: Int)
    /// #224.8: a question was skipped (button or voice); `quick` = the quick quiz was on.
    case questionSkipped(quick: Bool)
    /// #255: the report sheet opened from the ⋯ menu (sent reports are the
    /// server's `question_reported`).
    case questionReportOpened(screen: QuestionReportScreen)
    /// #255 step 255.5: "Give me the point" was tapped after a report that said
    /// the answer should have counted; `outcome` is how the call ended.
    case answerAcceptTapped(outcome: AnswerAcceptOutcome)
    /// #253.1: a quick game's time ran out on a question. `draftSent` = a
    /// typed answer not sent yet went out; otherwise the question counts wrong.
    /// #263.7 — beta feedback 2026-12-14: `retried` = the question had its one
    /// re-ask ("didn't catch that") before the time ran out.
    case quickAnswerTimedOut(mode: QuickTimeoutMode, kind: ResultQuestionKind, draftSent: Bool, retried: Bool)
    /// #263.7: the app did not capture a spoken answer. `code` = what was
    /// missed, `heardSpeech` = the voice detector heard the player, `outcome`
    /// = what the app did (asked again, opened the no-answer sheet, or timed
    /// the question out in a quick game).
    case answerRetry(quick: Bool, code: AnswerMissCode, heardSpeech: Bool, outcome: AnswerMissOutcome)
    /// #233: the custom pack topic check before payment; `verdict` is
    /// ok / softened / blocked, or "error" when the check could not run.
    case packTopicChecked(verdict: String)
    /// #256.6a: the host opened the custom-pack order from the together picker.
    case packOrderOpened(source: PackOrderSource)
    /// #232: the first-launch "quiz link from a friend?" Paste button was used.
    case sharedQuizPasted(outcome: SharedQuizPasteOutcome)
    /// #236: the Home switch "Kvíz | S deťmi" changed the mode.
    case familyModeChanged(enabled: Bool)
    /// #236: an age band was picked; `firstTime` = the first-flip sheet. The
    /// band is the round's content setting, never a property of the player.
    case familyBandSelected(band: FamilyBand, firstTime: Bool)
    /// #236: a topic was picked on the deck or in the Téma menu.
    case familyTopicSelected(band: FamilyBand, topic: String)
    /// #236: `/start` answered `family_topic_empty`; Home hid the topic.
    case familyTopicEmpty(band: FamilyBand, topic: String)
    /// #242: a quiz started with a free rotating extra category selected.
    case extraCategoryQuizStarted(category: String)
    case roomSettingsChanged(setting: RoomSettingKind, value: String, surface: RoomSettingsSurface)
    /// #253: the microphone was asked for outside the first launch.
    case micPermissionAsked(source: MicPermissionSource, granted: Bool)
    /// #257.4: the explanation before the permissions, when "Voice" is turned on at Home.
    case homeVoiceExplanation(outcome: HomeVoiceExplanationOutcome)
    /// #253 / #257.3: the Home "All quiz settings" disclosure was opened.
    case homePlaySettingsOpened
    /// #257.5: a quiz was started by saying "start" on Home.
    case homeVoiceStart
    /// Batch 2 of the analytics audit: an error screen came up in a round.
    /// `question` = the 1-based question on screen.
    case errorShown(context: ErrorShownContext, kind: ErrorShownKind, question: Int)
    /// A read-aloud (question, explanation, recap, a question's sound) failed: the app went silent.
    case readAloudFailed(target: ReadAloudFailureTarget)
    /// #267: "Play sound" played the clip of a sound question.
    case soundClipPlayed(screen: QuestionReportScreen)
    /// #267: a sound question whose audio could not be loaded made way for another.
    case soundQuestionReplaced
    /// A guest could not join a game together; `via` as `RoomInvite.via`.
    case roomJoinFailed(reason: RoomJoinFailure, via: String)
    /// The paywall was open but the store returned no products.
    case paywallProductsMissing(source: PaywallSource)
    /// Batch 3 of the analytics audit: the system share sheet closed. `channel`
    /// is the coarse bucket of the app picked; nil when nothing was sent.
    case shareSheetClosed(content: ShareSheetContent, completed: Bool, channel: ShareChannel?)
    /// A player changed a setting; `value` is a bool, a number or an enum code, never text.
    case settingChanged(setting: String, value: AnalyticsValue)

    var name: String {
        switch self {
        case .appOpened: "app_opened"
        case .quizContext: "quiz_context"
        case .quizAbandoned: "quiz_abandoned"
        case .answerSubmitted: "answer_submitted"
        case .voiceCaptureFailed: "voice_capture_failed"
        case .answerCaptured: "answer_captured"
        case .voiceExperimentGuard: "voice_experiment_guard"
        case .voiceCommand: "voice_command"
        case .voiceCommandWindow: "voice_command_window"
        case .voiceCommandsTurnedOn: "voice_commands_turned_on"
        case .paywallViewed: "paywall_viewed"
        case .purchaseResult: "purchase_result"
        case .restoreResult: "restore_result"
        case .signInPromptShown: "sign_in_prompt_shown"
        case .signInPromptResult: "sign_in_prompt_result"
        case .profileOpened: "profile_opened"
        case .recapShared: "recap_shared"
        case .togetherOpened: "together_opened"
        case .playerNameChanged: "player_name_changed"
        case .roomSettingsChanged: "room_settings_changed"
        case .roomPauseChanged: "room_pause_changed"
        case .roomGuestReadAloud: "room_guest_read_aloud"
        case .roomClosed: "room_closed"
        case .roomRankingShared: "room_ranking_shared"
        case .homeCategoryPickerOpened: "home_category_picker_opened"
        case .resultQuestionOpened: "result_question_opened"
        case .quickGameChanged: "quick_game_changed"
        case .silentModeChanged: "silent_mode_changed"
        case .homeSettingsOpened: "home_settings_opened"
        case .voiceLimitNoticeShown: "voice_limit_notice_shown"
        case .homeRoundLengthChanged: "home_round_length_changed"
        case .questionSkipped: "question_skipped"
        case .questionReportOpened: "question_report_opened"
        case .answerAcceptTapped: "answer_accept_tapped"
        case .quickAnswerTimedOut: "quick_answer_timed_out"
        case .answerRetry: "answer_retry"
        case .packTopicChecked: "pack_topic_checked"
        case .packOrderOpened: "pack_order_opened"
        case .sharedQuizPasted: "shared_quiz_pasted"
        case .familyModeChanged: "family_mode_changed"
        case .familyBandSelected: "family_band_selected"
        case .familyTopicSelected: "family_topic_selected"
        case .familyTopicEmpty: "family_topic_empty"
        case .extraCategoryQuizStarted: "extra_category_quiz_started"
        case .micPermissionAsked: "mic_permission_asked"
        case .homeVoiceExplanation: "home_voice_explanation"
        case .homePlaySettingsOpened: "home_play_settings_opened"
        case .homeVoiceStart: "home_voice_start"
        case .errorShown: "error_shown"
        case .readAloudFailed: "read_aloud_failed"
        case .soundClipPlayed: "sound_clip_played"
        case .soundQuestionReplaced: "sound_question_replaced"
        case .roomJoinFailed: "room_join_failed"
        case .paywallProductsMissing: "paywall_products_missing"
        case .shareSheetClosed: "share_sheet_closed"
        case .settingChanged: "setting_changed"
        }
    }

    /// A nil value (an unknown question id) leaves its key out.
    var properties: [String: AnalyticsValue] {
        let pairs: [(String, AnalyticsValue?)] = switch self {
        case let .appOpened(launch, language):
            [("launch", .string(launch.rawValue)), ("language", language.map { .string($0) })]
        case let .quizContext(audioRoute, voiceCommandsEnabled, entryPoint, timezone, quickGame, silentMode):
            [
                ("audio_route", .string(audioRoute.rawValue)),
                ("voice_commands_enabled", .bool(voiceCommandsEnabled)),
                ("entry_point", .string(entryPoint.rawValue)),
                ("timezone", .string(timezone)),
                ("quick_game", .bool(quickGame)),
                ("silent_mode", .bool(silentMode)),
            ]
        case let .quizAbandoned(questionsAnswered, phase, reason, question):
            [
                ("questions_answered", .int(questionsAnswered)),
                ("phase", .string(phase)),
                ("reason", .string(reason.rawValue)),
                ("question", .int(question)),
            ]
        case let .answerSubmitted(inputMode, questionId, isRetry, latencyMs):
            [
                ("input_mode", .string(inputMode.rawValue)),
                ("question_id", questionId.map { .string($0) }),
                ("is_retry", .bool(isRetry)),
                ("latency_ms", latencyMs.map { .int($0) }),
            ]
        case let .voiceCaptureFailed(reason, questionId):
            [("reason", .string(reason.rawValue)), ("question_id", questionId.map { .string($0) })]
        case let .answerCaptured(report):
            report.propertyPairs
        case let .voiceExperimentGuard(flag, fromRoute, toRoute, expGen):
            [
                ("flag", .string(flag.rawValue)),
                ("reason", .string("output_route_changed")),
                ("from_route", .string(fromRoute)),
                ("to_route", .string(toRoute)),
                ("exp_gen", .int(expGen)),
            ]
        case let .voiceCommand(command, phase, language, path, speechEndMs):
            [
                ("command", .string(command.rawValue)),
                ("phase", .string(phase)),
                ("language", language.map { .string($0) }),
                ("path", path.map { .string($0) }),
                ("speech_end_ms", speechEndMs.map { .int($0) }),
            ]
        case let .voiceCommandWindow(report):
            report.propertyPairs
        case let .voiceCommandsTurnedOn(source, result):
            [("source", .string(source.rawValue)), ("result", .string(result.rawValue))]
        case let .paywallViewed(source):
            [("source", .string(source.rawValue))]
        case let .purchaseResult(productId, kind, outcome, questionCount):
            [
                ("product_id", .string(productId)),
                ("kind", .string(kind.rawValue)),
                ("outcome", .string(outcome.rawValue)),
                ("question_count", questionCount.map { .int($0) }),
            ]
        case let .restoreResult(outcome):
            [("outcome", .string(outcome.rawValue))]
        case let .signInPromptShown(kind):
            [("kind", .string(kind.rawValue))]
        case let .signInPromptResult(kind, outcome):
            [("kind", .string(kind.rawValue)), ("outcome", .string(outcome.rawValue))]
        case let .profileOpened(hasAccount):
            [("has_account", .bool(hasAccount))]
        case let .recapShared(kind):
            [("kind", .string(kind))]
        case .togetherOpened, .playerNameChanged, .homeSettingsOpened, .voiceLimitNoticeShown, .homePlaySettingsOpened, .homeVoiceStart,
             .soundQuestionReplaced:
            []
        case let .homeRoundLengthChanged(questions):
            [("questions", .int(questions))]
        case let .roomPauseChanged(paused, question, phase):
            [("paused", .bool(paused)), ("question", .int(question)), ("phase", .string(phase))]
        case let .roomGuestReadAloud(on, via, sameNetwork):
            [("on", .bool(on)), ("via", .string(via)), ("same_network", .string(sameNetwork))]
        case let .roomClosed(reason, players, questions):
            [("reason", .string(reason.rawValue)), ("players", .int(players)), ("questions", .int(questions))]
        case let .roomRankingShared(role, players):
            [("role", .string(role)), ("players", .int(players))]
        case let .homeCategoryPickerOpened(source):
            [("source", .string(source.rawValue))]
        case let .resultQuestionOpened(kind, verdict):
            [("kind", .string(kind.rawValue)), ("verdict", .string(verdict.rawValue))]
        case let .quickGameChanged(enabled):
            [("enabled", .bool(enabled))]
        case let .silentModeChanged(enabled):
            [("enabled", .bool(enabled))]
        case let .questionSkipped(quick):
            [("quick", .bool(quick))]
        case let .questionReportOpened(screen), let .soundClipPlayed(screen):
            [("screen", .string(screen.rawValue))]
        case let .answerAcceptTapped(outcome):
            [("outcome", .string(outcome.rawValue))]
        case let .quickAnswerTimedOut(mode, kind, draftSent, retried):
            [
                ("mode", .string(mode.rawValue)), ("kind", .string(kind.rawValue)),
                ("draft_sent", .bool(draftSent)), ("retried", .bool(retried)),
            ]
        case let .answerRetry(quick, code, heardSpeech, outcome):
            [
                ("quick", .bool(quick)), ("code", .string(code.rawValue)),
                ("heard_speech", .bool(heardSpeech)), ("outcome", .string(outcome.rawValue)),
            ]
        case let .packTopicChecked(verdict):
            [("verdict", .string(verdict))]
        case let .packOrderOpened(source):
            [("source", .string(source.rawValue))]
        case let .sharedQuizPasted(outcome):
            [("outcome", .string(outcome.rawValue))]
        case let .familyModeChanged(enabled):
            [("enabled", .bool(enabled))]
        case let .familyBandSelected(band, firstTime):
            [("band", .string(band.rawValue)), ("first_time", .bool(firstTime))]
        case let .familyTopicSelected(band, topic), let .familyTopicEmpty(band, topic):
            [("band", .string(band.rawValue)), ("topic", .string(topic))]
        case let .extraCategoryQuizStarted(category):
            [("category", .string(category))]
        case let .roomSettingsChanged(setting, value, surface):
            [("setting", .string(setting.rawValue)), ("value", .string(value)), ("surface", .string(surface.rawValue))]
        case let .micPermissionAsked(source, granted):
            [("source", .string(source.rawValue)), ("granted", .bool(granted))]
        case let .homeVoiceExplanation(outcome):
            [("outcome", .string(outcome.rawValue))]
        case let .errorShown(context, kind, question):
            [("context", .string(context.rawValue)), ("kind", .string(kind.rawValue)), ("question", .int(question))]
        case let .readAloudFailed(target):
            [("target", .string(target.rawValue))]
        case let .roomJoinFailed(reason, via):
            [("reason", .string(reason.rawValue)), ("via", .string(via))]
        case let .paywallProductsMissing(source):
            [("source", .string(source.rawValue))]
        case let .shareSheetClosed(content, completed, channel):
            [("content", .string(content.rawValue)), ("completed", .bool(completed)), ("channel", channel.map { .string($0.rawValue) })]
        case let .settingChanged(setting, value):
            [("setting", .string(setting)), ("value", value)]
        }
        return pairs.reduce(into: [:]) { result, pair in
            if let value = pair.1 { result[pair.0] = value }
        }
    }
}

/// One property value on the wire: a bare JSON string, number or boolean.
nonisolated enum AnalyticsValue: Encodable, Equatable, Sendable {
    case string(String)
    case int(Int)
    case bool(Bool)

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case let .string(value): try container.encode(value)
        case let .int(value): try container.encode(value)
        case let .bool(value): try container.encode(value)
        }
    }
}

// MARK: - Property values

/// #255 step 255.5: how a taken point ended: the server gave it, the call
/// failed (the button stays for a retry), or the server refused it.
enum AnswerAcceptOutcome: String {
    case ok
    case failed
    case refused
}

/// #232: what the pasted text was.
enum SharedQuizPasteOutcome: String {
    case opened
    case notALink = "not_a_link"
}

/// Where the multi-category picker was opened from on Home.
enum CategoryPickerSource: String {
    case deckButton = "deck_button"
    case pill
}

enum ResultQuestionKind: String {
    case open
    case mcq
}

/// #253.1: how the quick game was played when its time ran out.
enum QuickTimeoutMode: String {
    case voice
    case silent
}

/// #263.7: what kind of answer the app did not capture.
enum AnswerMissCode: String {
    /// Nothing was heard in the answer window.
    case silence
    /// The player was heard, but no answer came out of it.
    case notUnderstood = "not_understood"
    /// A multiple-choice answer that named no single option.
    case mcqUnmatched = "mcq_unmatched"
}

/// #263.7: what the app did about an answer it did not capture.
enum AnswerMissOutcome: String {
    /// "Didn't catch that" and the mic opened again for the same question.
    case retry
    /// The no-answer sheet (Repeat / Again / Next).
    case sheet
    /// A quick game's question was over and counts wrong.
    case timeout
}

enum ResultQuestionVerdict: String {
    case correct
    case incorrect
    case skipped
}

enum AppLaunchKind: String {
    case cold
    case foreground
}

/// #237: where the player turned voice commands on. `onboarding` belongs
/// to builds before #253 made the start setup the first launch.
enum VoiceCommandsSource: String {
    case listenBar = "listen_bar"
    /// #257.4: turning "Voice" on at Home.
    case homeVoice = "home_voice"
}

/// #257.4: what the player did with the explanation before the permissions.
enum HomeVoiceExplanationOutcome: String {
    case shown
    case continued
    case notNow = "not_now"
}

/// #253: where the microphone was asked for, now that the first launch
/// does not ask (founder 2026-12-02).
enum MicPermissionSource: String {
    /// The first voice quiz, when the setup was skipped or answered "off".
    case quizStart = "quiz_start"
    /// #257.4: turning "Voice" on at Home.
    case homeVoice = "home_voice"
}

/// #237: what iOS answered the speech-recognition request.
enum VoiceCommandsPermissionResult: String {
    case granted
    case denied
}

enum QuizEntryPoint: String {
    case home
    case pack
    case playAgain = "play_again"
    case retry

    /// Where a quiz start came from: a pack id, or the screen the start left.
    init(packId: String?, startedFrom state: QuizState) {
        if packId != nil {
            self = .pack
            return
        }
        switch state {
        case .finished: self = .playAgain
        case .error: self = .retry
        default: self = .home
        }
    }
}

/// Where the quiz's sound is going — the usage-context signal (car vs. home
/// vs. party). Only the route class leaves the device, never a device name.
enum AudioRouteKind: String {
    case carplay
    case bluetooth
    case speaker
    case headphones
    case airplay
    case other

    init(port: AVAudioSession.Port?) {
        switch port {
        case .carAudio: self = .carplay
        case .bluetoothA2DP, .bluetoothHFP, .bluetoothLE: self = .bluetooth
        case .builtInSpeaker, .builtInReceiver: self = .speaker
        case .headphones: self = .headphones
        case .airPlay: self = .airplay
        default: self = .other
        }
    }

    static var current: AudioRouteKind {
        AudioRouteKind(port: AVAudioSession.sharedInstance().currentRoute.outputs.first?.portType)
    }
}

enum AnswerInputMode: String {
    case voice
    case tap
    case typed
}

/// Why an on-device answer capture produced nothing to submit. Server-side
/// rejections are the server's `transcription_failed`, never this.
enum VoiceCaptureFailure: String {
    case tooShort = "too_short"
    case emptyTranscript = "empty_transcript"
    case sttTimeout = "stt_timeout"
    case sttCommitFailed = "stt_commit_failed"
    case recorderFailed = "recorder_failed"
    /// #240: the microphone is refused in iOS Settings, so no recording was started.
    case micDenied = "mic_denied"
}

/// #240.9: how the player left a round before its end.
enum QuizLeaveReason: String {
    /// ✕ → End quiz: straight to Home.
    case endQuiz = "end_quiz"
    /// ✕ → End & See Results: the score screen for what was answered.
    case endWithResults = "end_with_results"
    /// Go Home from the error screen of a round.
    case errorScreen = "error_screen"
}

/// #256.6a: the screen that opened the custom-pack order.
enum PackOrderSource: String {
    case roomContent = "room_content"
}

enum PaywallSource: String {
    case quota
    case home
    /// #216.3: the plan card on the Profile tab.
    case profile
    case settings
    case completion
    /// 2026-11-21: the Plus link in the "voice answers used up" notice.
    case voiceLimit = "voice_limit"
}

enum PurchaseKind: String {
    case subscription
    case credits
    case customPack = "custom_pack"
}

enum PurchaseResultOutcome: String {
    case success
    case cancelled
    case failed
    case pending
}

enum RestoreOutcome: String {
    case success
    case nothingToRestore = "nothing_to_restore"
    case failed
}

/// #217.4: what the sign-in prompt was shown for.
enum SignInPromptKind: String {
    case plus
    case credit
    case customPack = "custom_pack"
}

/// #217.4: how the sign-in prompt closed. A swipe down counts as dismissed.
enum SignInPromptOutcome: String {
    case signedIn = "signed_in"
    case dismissed
}

/// #213.8: which rule of a game together changed.
enum RoomSettingKind: String {
    case revealMode = "reveal_mode"
    case thinkingSeconds = "thinking_seconds"
    case readsAloud = "reads_aloud"
    case categories
}

/// #240.9: how a game together closed on the host's phone.
enum RoomCloseReason: String {
    /// Left after the final ranking (or started "play again").
    case finished
    /// Left while a question was being played.
    case hostLeft = "host_left"
    /// Left the lobby before the first question.
    case neverStarted = "never_started"
    /// The room was gone (expired or removed) while the game was open.
    case expired
}

/// #213.8: where the host changed it: before the start or during the game.
enum RoomSettingsSurface: String {
    case lobby
    case inGame = "in_game"
}

/// Which step of a round an error screen came from (`ErrorContext`, as the audit names it).
enum ErrorShownContext: String {
    case start, submit, recording, general

    init(_ context: ErrorContext) {
        self = switch context {
        case .initialization: .start
        case .submission: .submit
        case .recording: .recording
        case .general: .general
        }
    }
}

/// What kind of failure the error screen shows, bucketed like `AppErrorModel.from`.
enum ErrorShownKind: String {
    case offline
    case timeout
    case server
    case sessionLost = "session_lost"
    case badResponse = "bad_response"
    case other

    init(_ error: Error?) {
        if let urlError = error as? URLError {
            switch urlError.code {
            case .notConnectedToInternet, .networkConnectionLost: self = .offline
            case .timedOut: self = .timeout
            default: self = .other
            }
        } else if let networkError = error as? NetworkError {
            switch networkError {
            case .sessionNotFound, .questionMismatch: self = .sessionLost
            case let .serverError(statusCode, _) where statusCode >= 500 || statusCode == 429: self = .server
            case .decodingError, .invalidResponse: self = .badResponse
            default: self = .other
            }
        } else {
            self = .other
        }
    }
}

/// Which read-aloud went silent.
enum ReadAloudFailureTarget: String {
    case question, explanation, recap, sound

    init(_ target: ReadAloudTarget) {
        self = switch target {
        case .explanation: .explanation
        case .recapSummary, .recapEntry: .recap
        case .sound: .sound
        }
    }
}

/// Why a guest could not join a game together (the same buckets `joinMessage` words).
enum RoomJoinFailure: String {
    case gone, full, offline, other

    init(_ error: Error) {
        if let urlError = error as? URLError,
           [.notConnectedToInternet, .networkConnectionLost, .timedOut].contains(urlError.code)
        {
            self = .offline
            return
        }
        self = switch error {
        case NetworkError.serverError(statusCode: 404, _): .gone
        case NetworkError.serverError(statusCode: 409, "Everyone needs the latest app to play a pack that is still being made"): .other
        case NetworkError.serverError(statusCode: 409, _): .full
        default: .other
        }
    }
}

/// What the share sheet carried (the data and diagnostics exports are not tracked).
enum ShareSheetContent: String {
    case quizLink = "quiz_link"
    case ranking
}

/// The app a share went out through, in five fixed buckets. The raw activity
/// type and the recipient are never sent.
enum ShareChannel: String {
    case messages, whatsapp, mail, copy, other

    /// `activityType` is `UIActivity.ActivityType.rawValue`.
    init(activityType: String?) {
        switch activityType {
        case "com.apple.UIKit.activity.Message": self = .messages
        case "com.apple.UIKit.activity.Mail": self = .mail
        case "com.apple.UIKit.activity.CopyToPasteboard": self = .copy
        case let type? where type.lowercased().contains("whatsapp"): self = .whatsapp
        default: self = .other
        }
    }
}
