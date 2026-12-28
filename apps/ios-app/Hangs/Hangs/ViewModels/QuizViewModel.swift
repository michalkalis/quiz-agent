//
//  QuizViewModel.swift
//  Hangs
//
//  Core quiz flow and state management
//

import Combine
import Clocks
import Foundation
import os
import Sentry

/// Error context for distinguishing error types
enum ErrorContext: Sendable {
    case initialization // Error during session creation or quiz start
    case submission // Error during answer submission
    case recording // Error during audio recording
    case general // Other errors
}

/// Quiz state machine
enum QuizState: Sendable {
    case idle
    case startingQuiz
    case askingQuestion
    /// #182: the custom pack is still generating and the next question is not
    /// ready yet. Client-only sub-state — the backend session phase stays
    /// `asking` (see `packages/shared/quiz_shared/models/phase.py`); the quiz is
    /// NOT finished and a poll is running for the question that is on its way.
    case awaitingQuestion
    case recording
    case processing
    case skipping
    case showingResult(question: Question, evaluation: Evaluation)
    case finished
    case error(message: String, context: ErrorContext)
}

// Custom Equatable: compares cases only (ignores associated values) to preserve animation behavior
extension QuizState: Equatable {
    static func == (lhs: QuizState, rhs: QuizState) -> Bool {
        switch (lhs, rhs) {
        case (.idle, .idle),
             (.startingQuiz, .startingQuiz),
             (.askingQuestion, .askingQuestion),
             (.awaitingQuestion, .awaitingQuestion),
             (.recording, .recording),
             (.processing, .processing),
             (.skipping, .skipping),
             (.showingResult, .showingResult),
             (.finished, .finished),
             (.error, .error):
            return true
        default:
            return false
        }
    }
}

extension QuizState {
    var isShowingResult: Bool {
        if case .showingResult = self { return true }
        return false
    }

    var isError: Bool {
        if case .error = self { return true }
        return false
    }

    /// Short label for logging (no associated values)
    var label: String {
        switch self {
        case .idle: return "idle"
        case .startingQuiz: return "startingQuiz"
        case .askingQuestion: return "askingQuestion"
        case .awaitingQuestion: return "awaitingQuestion"
        case .recording: return "recording"
        case .processing: return "processing"
        case .skipping: return "skipping"
        case .showingResult: return "showingResult"
        case .finished: return "finished"
        case .error: return "error"
        }
    }

    /// Valid successor states for state machine validation.
    /// Every state includes "idle" as a valid transition to support resetState()/resetToHome()
    /// being called from any phase. "processing" is added to showingResult for resubmitAnswer().
    var validTransitions: Set<String> {
        switch self {
        case .idle: return ["startingQuiz"]
        // "finished" is the #205 daily challenge already played today: the
        // start returns its result instead of a session.
        case .startingQuiz: return ["askingQuestion", "awaitingQuestion", "finished", "error", "idle"]
        // "finished" on askingQuestion/recording is the early-exit-with-results
        // path (founder 2026-08-03): X → "End & See Results" lands on the
        // score screen mid-question.
        case .askingQuestion: return ["recording", "processing", "skipping", "finished", "error", "idle"]
        // #182: the pack ran ahead of the generator. The only ways out are the
        // question that lands, the pack closing (finished), a failed poll, or a
        // teardown — never back into a capture state, since there is nothing to
        // answer while we wait.
        case .awaitingQuestion: return ["askingQuestion", "finished", "error", "idle"]
        case .recording: return ["processing", "skipping", "askingQuestion", "finished", "error", "idle"]
        // "finished" on processing/skipping is the #132 E deferred-reveal path:
        // with reveal-at-end there is no result interstitial, so the last
        // question's evaluation lands directly on the recap.
        // #182: "awaitingQuestion" on the advance paths is the pack-still-generating
        // branch — the player caught up with the generator, so the next question
        // is pending instead of present.
        case .processing: return ["showingResult", "skipping", "askingQuestion", "awaitingQuestion", "finished", "error", "idle"]
        case .skipping: return ["showingResult", "askingQuestion", "awaitingQuestion", "finished", "error", "idle"]
        case .showingResult: return ["askingQuestion", "awaitingQuestion", "processing", "finished", "idle"]
        case .finished: return ["idle", "startingQuiz"]
        case .error: return ["idle", "askingQuestion", "startingQuiz"]
        }
    }
}

/// Main quiz view model coordinating all services
@MainActor
final class QuizViewModel: ObservableObject {
    // MARK: - Published State

    @Published var quizState: QuizState = .idle {
        // #235 F3: a "can't be read" note belongs to the screen it was shown on.
        didSet {
            guard quizState != oldValue else { return }
            if readAloudFailure != nil { readAloudFailure = nil }
            if soundClipPhase != .idle { soundClipPhase = .idle }
        }
    }

    @Published var currentQuestion: Question? {
        // #186 step 1: entering a question starts its first attempt — anything
        // still in flight for the previous question loses ownership here.
        didSet {
            guard currentQuestion?.id != oldValue?.id else { return }
            attemptLedger.begin(questionId: currentQuestion?.id, reason: "question")
        }
    }

    @Published var currentSession: QuizSession?
    /// #224.8: the right answer of the question a quick quiz just skipped,
    /// shown briefly on the next one (`QuizViewModel+QuickGame`).
    @Published var quickSkipNote: String?
    /// #253.1: the question a quick game's deadline skipped; its result
    /// counts as a wrong answer (`QuizViewModel+QuickGame`).
    var quickTimeoutQuestionId: String?
    /// #253.1: what the player has typed on the open question, sent when a
    /// quick game's time runs out (`noteTypedDraft`).
    var typedAnswerDraft: (questionId: String, text: String)?
    /// #200: the custom pack the latest start asked for, nil for the shared
    /// library. Kept from the start request, not the created session, so a
    /// start that failed before its session existed still retries the same
    /// pack, and every "again" path (Play Again, Try Again, spoken "znova")
    /// replays it. Home's pack card spins on it while the start runs.
    @Published private(set) var activePack: PackPlay?
    /// #198.4: the quiz cards take the pack's colour from it; the session
    /// response does not echo it.
    var activePackId: String? { activePack?.packId }
    /// #200: set instead of starting when the phone has already played every
    /// question of the pack. Non-nil drives the "play it again from the start?"
    /// alert; the quiz has NOT started while it is set. Written only by
    /// `QuizViewModel+PackProgress`.
    @Published var packRestartOffer: PackPlay?
    /// #205: set while the round plays (or just played) the daily challenge;
    /// the rules it changes are listed on `DailyRound`. Set by the start,
    /// cleared by the next start and by every return Home.
    @Published var activeDaily: DailyRound?
    /// #232: set while the round plays (or just played) a quiz from a friend's
    /// link; its round end shows the comparison. Cleared like `activeDaily`.
    @Published var activeShare: SharedQuizPlay?
    /// #232: a link that could not be played (already played, gone); Home
    /// shows it once. The start never reaches the error screen for it.
    @Published var sharedQuizNotice: String?
    /// #232: the comparison of a link this player cannot play again (the
    /// sender's own link, a friend's already played one); Home shows it.
    @Published var sharedQuizComparison: SharedQuizPlay?
    /// #240 (audit finding 8): the session the player left early with "End
    /// quiz". The server deactivates it, so a link made from it always fails.
    var endedEarlySessionId: String?

    // MARK: Extra categories (#242, rules in QuizViewModel+ExtraCategories)

    /// The free rotating categories the server offers now for the quiz
    /// language; empty while the switch is off or the list has not arrived.
    @Published var extraCatalog: [ExtraCategory] = []
    /// Home's calm alert for an extra category that is gone or played through.
    @Published var extraCategoryNotice: String?

    // MARK: Family mode (#236, rules in QuizViewModel+Family)

    /// The mode as the parent left it; saved on every change.
    @Published var familySettings = FamilySettings()
    /// The server's topics per band for the quiz language; empty while the
    /// server switch is off for this build, which hides the mode.
    @Published var familyCatalog: [FamilyBand: [FamilyTopic]] = [:]
    /// Topics the server answered `family_topic_empty` for, as "band/key";
    /// hidden until the next launch (never saved).
    @Published var hiddenFamilyTopics: Set<String> = []
    /// The age sheet ("Pre aký vek?") is up: the first flip to the mode.
    @Published var showingFamilyBandSheet = false
    /// The family round of the latest start, kept like `activePack` so Play
    /// Again and Try Again replay it. Cleared by every return Home.
    @Published var activeFamily: FamilyRound?

    // Derived projections over `currentSession` (#113 T7) — no stored backing,
    // so they can never drift from the session (kills the stale-projection bug
    // where "Play Again" carried the finished quiz's totals into the new quiz's
    // first render). Change notifications ride `currentSession`'s @Published.
    var score: Double { currentSession?.participants.first?.score ?? 0.0 }
    var questionsAnswered: Int { currentSession?.participants.first?.answeredCount ?? 0 }

    /// 1-based number of the question the quiz screens are about: the one on
    /// screen, or the one whose result is showing. Built on the backend's
    /// `askedCount` (answered OR skipped) — never on `questionsAnswered`, which a
    /// skip does not move, so the counter used to fall back by one after a skip
    /// (Q3 → skip → "2/10"). nil = a backend that predates `asked_count`; the
    /// views then keep their old answered-count derivation.
    var askedQuestionNumber: Int? {
        guard let asked = currentSession?.askedCount else { return nil }
        // Waiting for a pack question: the counter names the one being prepared.
        if quizState == .awaitingQuestion { return asked + 1 }
        // A verdict response that also served the next question already counts
        // it; that question waits in `nextQuestion` until the result is left.
        return nextQuestion == nil ? asked : asked - 1
    }

    // Per-session evaluation tallies for the completion breakdown (54.13) —
    // partials and skips land in neither bucket.
    @Published var sessionCorrectCount: Int = 0
    @Published var sessionIncorrectCount: Int = 0

    /// #132 Track E: the running set's per-question results, frozen at result
    /// time for the end-of-set recap. Captured in BOTH reveal modes so a
    /// mid-set settings flip still yields a complete recap; cleared on quiz
    /// start and in `resetState`.
    @Published private(set) var recapEntries: [RecapEntry] = []

    /// #255 step 255.5: the player took the point for recap question `number`.
    func markRecapEntryAccepted(number: Int) {
        guard let index = recapEntries.firstIndex(where: { $0.id == number }) else { return }
        recapEntries[index] = recapEntries[index].acceptedByPlayer()
    }

    /// #255 step 255.5: where the "Give me the point" offer stands, for the
    /// question whose result shows; see `QuizViewModel+AcceptAnswer`.
    @Published var acceptAnswerOffer: AcceptAnswerOfferState = .none
    /// Questions whose point the player took, with the verdict as it now
    /// stands: the result screen reads these instead of the graded one.
    @Published var acceptedEvaluations: [String: Evaluation] = [:]

    /// #132 Track E: whether the full recap summary narration is playing —
    /// drives the recap CTA's play/stop swap. Row-level "hear it" playback
    /// does not set this (it replaces the summary via the shared task key).
    @Published var isNarratingRecap: Bool = false
    /// #235 F3: the "hear it" whose read could not be fetched; its screen
    /// says so next to the button. Cleared by the next read that plays and
    /// by any screen change (`quizState`).
    @Published var readAloudFailure: ReadAloudTarget?
    /// #267: what the "Play sound" button of the question or result does now.
    @Published var soundClipPhase: SoundClipPhase = .idle
    /// #267: the note that a sound question made way for the one on screen.
    @Published var showsSoundReplacedNote = false
    /// #267: the question whose audio (with its clip) was heard to the end.
    var heardQuestionId: String?
    /// #267: the sound question the app is leaving because it could not play it.
    var unplayableQuestionId: String?
    /// The screen that opened the paywall now showing (analytics only).
    var paywallSource: PaywallSource?
    /// Test seam (#200): the recap reads itself aloud on appear. Auto-record,
    /// which used to gate that, is always on now — a test that freezes the
    /// recap screen turns this off instead. Production never assigns it.
    var autoReadsRecap = true
    /// #174: set instead of starting when the pre-flight probe finds fewer
    /// unseen questions than the user asked for. Non-nil drives the
    /// "Not enough questions" alert; the quiz has NOT started while it is set.
    @Published private(set) var questionShortfall: QuestionShortfall?

    @Published var errorMessage: String? // Inline errors shown in QuestionView (e.g., recording failures)
    /// #253 (founder 2026-12-03): the app's own microphone explanation is on
    /// screen at a quiz start; iOS asks only after it is acknowledged.
    @Published var showsMicrophoneExplanation = false
    var microphoneExplanationAcknowledged: CheckedContinuation<Void, Never>?
    /// Display model for the full-screen Error state, built by `setError` via
    /// `AppErrorModel.from` so ErrorView shows localised copy + the right CTA (54.15).
    @Published private(set) var activeErrorModel: AppErrorModel?

    #if DEBUG
        /// Rich debug dump of the most recent error — type, localizedDescription, `String(reflecting:)`,
        /// and underlying NSError chain. Consumed by `DebugErrorDetailsView`. Populated alongside
        /// `setError(message:context:)` at catch sites that surface a caught `Error`.
        @Published var lastErrorDebugInfo: String?
    #endif

    // Paywall/quota/usage slice — owned by EntitlementReconciler (#113 T1).
    // Permanent forwarding accessors (decision 2) so views/tests keep binding
    // QuizViewModel; change notifications ride the re-published child
    // `objectWillChange` wired in `init`. Settable because ContentView
    // dismisses via `showPaywall = false` and tests seed usage/quota directly.
    var showPaywall: Bool {
        get { entitlementReconciler.showPaywall }
        set { entitlementReconciler.showPaywall = newValue }
    }

    /// #256: the once-a-month Plus warning before Voice pack credits.
    var showsPlusVoiceWarning: Bool {
        entitlementReconciler.showsPlusVoiceWarning
    }

    var quotaLimitError: QuotaLimitError? {
        get { entitlementReconciler.quotaLimitError }
        set { entitlementReconciler.quotaLimitError = newValue }
    }

    var usageInfo: UsageInfo? {
        get { entitlementReconciler.usageInfo }
        set { entitlementReconciler.usageInfo = newValue }
    }

    /// Load status of the `/usage` mirror — lets the Home card distinguish
    /// "still loading" from "failed" so it renders a retry placeholder instead
    /// of silently disappearing on a transient fetch failure (#FIX2).
    var usageLoadState: EntitlementReconciler.UsageLoadState {
        entitlementReconciler.usageLoadState
    }

    // MARK: - Answer Confirmation — forwarded to RecordingCoordinator (#113 T5)

    // Confirmation-modal slice — owned by RecordingCoordinator. Permanent
    // forwarding accessors (decision 2) so views/tests keep binding
    // QuizViewModel; change notifications ride the re-published child
    // `objectWillChange` wired in `init`. Settable: QuestionView binds the
    // sheet + transcript (`$viewModel.…`) and the façade itself writes them
    // (resubmitAnswer, resetState).
    var showAnswerConfirmation: Bool {
        get { recordingCoordinator.showAnswerConfirmation }
        set { recordingCoordinator.showAnswerConfirmation = newValue }
    }

    var transcribedAnswer: String {
        get { recordingCoordinator.transcribedAnswer }
        set { recordingCoordinator.transcribedAnswer = newValue }
    }

    /// #171 Track B: the sheet is up with a deliberately empty field (nothing
    /// was captured), not waiting on a transcript — QuestionView needs the
    /// distinction to choose between the no-answer body and the spinner.
    var noAnswerCaptured: Bool {
        get { recordingCoordinator.noAnswerCaptured }
        set { recordingCoordinator.noAnswerCaptured = newValue }
    }

    /// #185 track B (founder 2026-09-24): show "I didn't catch your answer,
    /// please try again" near the mic — from the automatic retry after an empty
    /// answer until its recording stops, spoken or muted alike.
    var showsEmptyAnswerRetryHint: Bool {
        guard let key = recordingCoordinator.emptyAnswerRetryHintQuestionKey,
              key == (currentQuestion?.id ?? "")
        else { return false }
        return quizState == .askingQuestion || quizState == .recording
    }

    /// #208.6 (founder 2026-10-16): once the player has thrown a transcript of
    /// this question away (Again, "znova", "nie", a new answer over it), the
    /// question screen and the answer sheet say the answer can be spelled. The
    /// rejected transcripts are keyed by question, so the next question starts
    /// without it. Never on MCQ: an option is named by its number or letter.
    var showsSpellingHint: Bool {
        guard let question = currentQuestion, !question.isMultipleChoice,
              recordingCoordinator.hasRejectedTranscriptOnCurrentQuestion
        else { return false }
        switch quizState {
        case .askingQuestion, .recording, .processing: return true
        default: return false
        }
    }

    /// #185 track F: the answer recording has heard the driver speak — the
    /// listen bar says "Hearing you…" instead of "Listening…" from here on.
    var isHearingAnswer: Bool {
        quizState == .recording && recordingCoordinator.speechDetectedDuringAutoRecord
    }

    /// #185 track F: the live mic level the listen bar breathes with. Observed
    /// by the bar's glow alone (see `RecordingInputLevel`).
    var recordingInputLevel: RecordingInputLevel { recordingCoordinator.inputLevel }
    /// #263.5: the command listener's mic level, for the listening buttons' orbs.
    var commandInputLevel: RecordingInputLevel { voiceCommandCoordinator.inputLevel }

    /// The line `showsEmptyAnswerRetryHint` puts on screen (#185 track G), or
    /// nil while there is none.
    var emptyAnswerRetryHintPrompt: SpokenPrompt? {
        showsEmptyAnswerRetryHint ? recordingCoordinator.emptyAnswerRetryPrompt : nil
    }

    /// #173 C2: the confirmation sheet stays up, in its evaluating state, from
    /// Confirm until the result lands.
    var isEvaluatingAnswer: Bool {
        get { recordingCoordinator.isEvaluatingAnswer }
        set { recordingCoordinator.isEvaluatingAnswer = newValue }
    }

    /// Auto-confirm countdown — owned by `ConfirmationState` inside
    /// RecordingCoordinator (#113 T7, its semantic owner); QuizTimersController
    /// ticks it via the injected write closure pointed at the child.
    var autoConfirmCountdown: Int {
        get { recordingCoordinator.autoConfirmCountdown }
        set { recordingCoordinator.autoConfirmCountdown = newValue }
    }

    /// #185: the sheet's countdown is held on purpose (read-back, a mic still
    /// coming up, the driver speaking, a spoken "stop") — not run out.
    var isAutoConfirmHeld: Bool { recordingCoordinator.countdownHold != nil }

    // MARK: - Timers — forwarded to QuizTimersController (#113 T4)

    // Timer slice — owned by QuizTimersController. Permanent forwarding
    // accessors (decision 2) so views/tests keep binding QuizViewModel;
    // change notifications ride the re-published child `objectWillChange`
    // wired in `init`. Settable: the façade writes them (resetState,
    // pauseQuiz/resumeAutoAdvance/continueToNext/proceedToNextQuestion,
    // startNewQuiz) and tests seed them directly.

    /// Auto-advance countdown for ResultView binding (single source of truth)
    /// — see `QuizTimersController.autoAdvanceCountdown`.
    var autoAdvanceCountdown: Int {
        get { quizTimersController.autoAdvanceCountdown }
        set { quizTimersController.autoAdvanceCountdown = newValue }
    }

    /// #240.9: the result's countdown length for its fill; while the verdict
    /// is still spoken, the pause that will follow it (#243.8: the preset's).
    var autoAdvanceTotal: Int {
        if isAwaitingSpokenVerdict { return resultPaceSeconds(afterSpokenVerdict: true) ?? 0 }
        let running = quizTimersController.autoAdvanceTotal
        return running > 0 ? running : resultPaceSeconds(afterSpokenVerdict: false) ?? 0
    }

    /// Thinking time countdown (visible on QuestionView before auto-recording)
    /// — see `QuizTimersController.thinkingTimeCountdown`.
    var thinkingTimeCountdown: Int {
        get { quizTimersController.thinkingTimeCountdown }
        set { quizTimersController.thinkingTimeCountdown = newValue }
    }

    /// Recording-window countdown (visible on QuestionView while recording) —
    /// see `QuizTimersController.recordingCountdown`.
    var recordingCountdown: Int {
        get { quizTimersController.recordingCountdown }
        set { quizTimersController.recordingCountdown = newValue }
    }

    /// #131 Track B — the ONE countdown the question screen shows, from the end
    /// of the question read to submit or expiry. It is a single VALUE, not a
    /// single timer: the think window while the driver is deciding, the
    /// recording window once the mic is open. The two hand over synchronously
    /// (see `RecordingCoordinator.startRecording`), so the number never blanks,
    /// freezes, or disappears — the founder rule after the 2026-07-29 field test.
    var answerWindowRemaining: Int {
        if quizState == .recording { return recordingCountdown }
        return quizTimersController.shownThinkingSeconds
    }

    /// The window `answerWindowRemaining` drains from — the line on the question
    /// card. 0 means "no countdown is running" (line hidden).
    var answerWindowTotal: Int {
        if quizState == .recording { return quizTimersController.recordingCountdownTotal }
        if answerWindowRemaining > 0 { return quizTimersController.deadlineWindowTotal ?? thinkWindowSeconds }
        return 0
    }

    /// The answer time stands still: the quiz is paused, or the player types
    /// against a held window (a quick game's clock runs on while typing).
    var isAnswerWindowFrozen: Bool {
        quizState == .askingQuestion && (isPaused || quizTimersController.isHeldForTyping)
    }

    /// Founder 2026-12-10, "time belongs to the question": the line on the
    /// bottom edge of the solo question card shows while an answer window runs.
    /// Only a timed game has one: an untimed game shows no line even if an
    /// internal window runs. The one switch for it, so every solo mode (voice, typing, silent,
    /// multiple choice) shows the same thing.
    var showsAnswerTimeLine: Bool {
        isQuickGame && answerWindowRemaining > 0 && answerWindowTotal > 0
    }

    /// The card keeps the line's slot while a window is set, even before it
    /// starts (the question is still read), so the question text does not
    /// jump when the line appears.
    var reservesAnswerTimeLine: Bool {
        isQuickGame && (showsAnswerTimeLine || thinkWindowSeconds > 0)
    }

    /// #240: the pause is the modal's own (`holdQuestionForModal`: Settings,
    /// the "End Quiz?" alert), not the player's, so closing the modal ends it.
    var isHeldByModal = false

    /// Quiz-level pause (#171 Track D; resets on the next question) — see
    /// `QuizTimersController.isPaused`.
    var isPaused: Bool {
        get { quizTimersController.isPaused }
        set {
            attemptLedger.latency.setPaused(newValue)
            quizTimersController.isPaused = newValue
        }
    }

    // MARK: - Voice Commands — forwarded to VoiceCommandCoordinator (#113 T3)

    // Voice-command slice — owned by VoiceCommandCoordinator. Permanent
    // forwarding accessors (decision 2) so views keep binding QuizViewModel;
    // change notifications ride the re-published child `objectWillChange`
    // wired in `init`.

    /// Recognizer availability mirror — see `VoiceCommandCoordinator.commandAvailability`
    /// (SettingsView status row).
    var commandAvailability: VoiceCommandAvailability { voiceCommandCoordinator.commandAvailability }

    /// #175: the command language (= quiz language) for the listening bar caption.
    var commandLanguage: CommandLanguage { voiceCommandCoordinator.commandLanguage }

    /// Release diagnostics (#96 P2) — see `VoiceCommandCoordinator.lastRecognizedCommand`
    /// (SettingsView diagnostics row).
    var lastRecognizedCommand: VoiceCommand? { voiceCommandCoordinator.lastRecognizedCommand }

    /// "LISTENING FOR COMMANDS" indicator hint — see
    /// `VoiceCommandCoordinator.commandListenerHint` (ListenBar call sites).
    var commandListenerHint: String? { voiceCommandCoordinator.commandListenerHint }

    /// #174: the command words under the listening bar, or nil when the driver has
    /// switched them off (`QuizSettings.voiceHintsVisible`). The bar itself is
    /// still gated on `commandListenerHint` — only the words go, the state stays.
    var voiceHintWords: String? {
        showsVoiceHints ? commandListenerHint : nil
    }

    /// Whether the "say …" words are currently shown (Settings mirrors this).
    var showsVoiceHints: Bool {
        QuizSettings.voiceHintsVisible(override: settings.voiceHintsEnabled)
    }

    /// #189: the confirmation/no-answer sheet's own listening-indicator state —
    /// see `VoiceCommandCoordinator.sheetListenerState`.
    var sheetListenerState: SheetListenerState? { voiceCommandCoordinator.sheetListenerState }

    /// #257: the confirmation sheet's "Again" button. Lit while the command window
    /// is live (`.listening`; the read-back gap before it is a plain button), mint
    /// for a moment once "again" fired, plain when commands are off.
    var sheetAgainState: LivingVoiceButtonState { sheetCommandState(for: .again) }

    /// #257: any command button on the confirmation / no-answer sheet.
    func sheetCommandState(for command: VoiceCommand) -> LivingVoiceButtonState {
        QuestionVoiceControls.buttonState(
            for: command,
            heard: commandHeard,
            isArmed: sheetListenerState == .listening
        )
    }

    /// #257: what the removed sheet bar said that no button can: "didn't catch that".
    var sheetVoiceNote: QuestionVoiceNote? {
        sheetListenerState == nil ? nil : QuestionVoiceNote.current(
            accessory: nil, feedback: voiceFeedbackPhase, answerNote: nil, isRecording: false
        )
    }

    /// #122 Variant C ambient-glow feedback phase — see
    /// `VoiceCommandCoordinator.voiceFeedbackPhase` (glow/bar call sites).
    var voiceFeedbackPhase: VoiceFeedbackPhase { voiceCommandCoordinator.voiceFeedbackPhase }

    /// #122 follow-up (TF 2026-10-07): the recognized-but-not-yet-fired command
    /// as the listen-bar caption (command language, verbatim), or `nil`.
    /// "What the app hears" (founder 2026-11-22). Never in a silent quiz.
    var commandHeard: CommandHeard? {
        isSilentMode ? nil : voiceCommandCoordinator.commandHeard
    }

    var recognizingWord: String? {
        voiceCommandCoordinator.recognizingCommand.map {
            VoiceCommandLexicon.recognizingCaption(
                $0, language: commandLanguage, on: voiceCommandCoordinator.currentCommandScreen
            )
        }
    }

    /// Fire-and-forget command-window sync for synchronous call sites
    /// (MAIN / +ScenePhase / SettingsView / HomeView; RecordingCoordinator
    /// reaches it via an injected closure) — see
    /// `VoiceCommandCoordinator.refreshCommandWindow`.
    func refreshCommandWindow() {
        voiceCommandCoordinator.refreshCommandWindow()
    }

    /// Single funnel for every earcon (77.10). Suppresses cues during question
    /// TTS (`isPlayingQuestionTTS`) so a tone never plays over the spoken
    /// question — the one hard rule for the language-neutral cue set.
    /// #188 G6 (founder 2026-10-06): only cues with a tone (`Earcon.hasTone`,
    /// the mic-live tone) are played as sound; every other cue is delivered as
    /// its haptic alone. The "Recording sounds" setting (#68) silences the
    /// mic-live tone too, its haptic stays (founder 2026-09-25: sound off =
    /// silent, the tap still confirms).
    func emitEarcon(_ earcon: Earcon) {
        guard !isPlayingQuestionTTS else { return }
        guard earcon.hasTone, audioSettings.recordingSoundsEnabled else {
            earconPlayer.playHaptic(earcon)
            return
        }
        earconPlayer.play(earcon)
    }

    // MARK: - Quiz Stats

    @Published var quizStats: QuizStats = .empty

    /// #251: which of the player's quizzes this is (finished ones + 1), taken
    /// at its start, for the think-phase hint schedule (`ThinkCommandHints`).
    var thinkHintQuizOrdinal = 1

    /// #251: the spoken tips this quiz has given (`VoiceTips`).
    var voiceTipProgress = VoiceTipProgress()

    /// Streak value immediately before the last recorded answer — captured because
    /// `quizStats.currentStreak` is already 0 by the time ResultView renders an
    /// incorrect answer (54.11).
    @Published var streakBeforeLastAnswer: Int = 0

    /// #240.9: the result's verdict is being spoken; its countdown starts
    /// when it ends. The result shows the countdown held full meanwhile, and
    /// a tap or STAY holds it as it would the countdown.
    @Published var isAwaitingSpokenVerdict = false

    /// #251: the explanation's speech, fetched once the answer is sent so the
    /// result reads it right after the verdict (`prefetchExplanationSpeech`).
    var explanationSpeechPrefetch: ExplanationSpeechPrefetch?

    // MARK: - Quiz Settings

    @Published var settings: QuizSettings = .default
    @Published var showingLanguagePicker = false

    /// The mute every playback path must honour. #208 (founder 2026-10-16):
    /// ONE persisted preference again. The quiz header's speaker button and the
    /// Settings "Sound" toggle both write `settings.isMuted`, so a mute tapped in
    /// one quiz holds for the next until the player changes it (this reverses
    /// #173's per-quiz mute on purpose). Silent mode mutes too
    /// (`audioSettings`), without touching that preference.
    var isAudioMuted: Bool { audioSettings.isMuted }

    // Computed properties for backward compatibility
    var selectedLanguage: Language {
        Language.selectable(settings.language)
    }

    // MARK: - Audio Device State — forwarded to AudioDeviceState (#113 T2)

    // Audio device slice — owned by AudioDeviceState. Permanent forwarding
    // accessors (decision 2) so views/tests keep binding QuizViewModel;
    // change notifications ride the re-published child `objectWillChange`
    // wired in `init`.
    var selectedAudioMode: AudioMode { audioDeviceState.selectedAudioMode }

    /// Available input devices from AudioService
    var availableInputDevices: [AudioDevice] { audioDeviceState.availableInputDevices }

    /// Currently selected input device (nil = automatic)
    var selectedInputDevice: AudioDevice? { audioDeviceState.selectedInputDevice }

    /// Display name for current input device
    var currentInputDeviceName: String { audioDeviceState.currentInputDeviceName }

    /// Sheet presentation state for microphone picker. Settable because
    /// SettingsView/HomeView present the sheet via `$viewModel.showingMicrophonePicker`.
    var showingMicrophonePicker: Bool {
        get { audioDeviceState.showingMicrophonePicker }
        set { audioDeviceState.showingMicrophonePicker = newValue }
    }

    // MARK: - Result Accessors (extract associated values for Views)

    /// The question being displayed on the result screen
    var resultQuestion: Question? {
        if case let .showingResult(question, _) = quizState { return question }
        return nil
    }

    /// The evaluation being displayed on the result screen
    var resultEvaluation: Evaluation? {
        if case let .showingResult(question, evaluation) = quizState {
            return acceptedEvaluations[question.id] ?? evaluation
        }
        return nil
    }

    // MARK: - State Machine

    /// Validated state transition with logging.
    /// Rejects invalid transitions and keeps current state — "crash-correct over crash-safe".
    /// A rejected transition is logged as an error and is a signal of a bug in the call site.
    /// Returns false if the transition was rejected; true if applied.
    @discardableResult
    func transition(to newState: QuizState, caller: String = #function) -> Bool { // internal for extensions
        let from = quizState.label
        let to = newState.label

        guard quizState.validTransitions.contains(to) else {
            Logger.quiz.error("❌ REJECTED transition: \(from) → \(to) [\(caller, privacy: .public)]")
            // #186 step 1: a rejected transition is a bug signal — it must reach
            // Sentry (with the input trail that led to it), not only OSLog.
            attemptLedger.reportRejectedTransition(from: from, to: to, caller: caller)
            return false
        }

        Logger.quiz.info("State: \(from) → \(to) [\(caller, privacy: .public)]")
        quizState = newState
        // #257.5: Home's "start" listener lets go of the microphone the moment
        // a start begins, before the session call (the quiz's own audio and
        // recording come after it); back on Home it is re-armed by the window.
        if to == "startingQuiz" { audioDeviceState.stopSilenceDetectionListening() }
        if to == "idle" { voiceCommandCoordinator.refreshCommandWindow() }
        // #251: the answer is on its way; its explanation's speech starts now.
        if to == "processing" { prefetchExplanationSpeech() }
        quizEndCommandsArmed = false
        roundEndLineStarted = false
        resultNextCommandArmed = false
        // T7 (decision 8): leaving the recording/processing phase-pair drops the
        // confirmation + capture subsets atomically via the owner child — never
        // mid-pair (recording → processing keeps in-flight state), and never the
        // question-scoped fields (see `resetOnPhaseExit`).
        let recordingPair = ["recording", "processing"]
        if recordingPair.contains(from), !recordingPair.contains(to) {
            recordingCoordinator.resetOnPhaseExit()
        }
        // #179 (founder TF 2026-09-14, findings 3+4): `.processing`/`.skipping`
        // render as a spinner with every control dead, and a submission whose
        // owning Task is orphaned has nothing left to fail it — so the pair itself
        // is bounded. Armed at the single choke point every entry goes through,
        // dropped on any exit (including the `.error` the watchdog itself causes).
        let submittingPair = ["processing", "skipping"]
        if submittingPair.contains(to) {
            if !submittingPair.contains(from) { stallEnteredAt = clock.now }
            armStallWatchdog()
        } else {
            stallEnteredAt = nil
            taskBag.cancel(.stallWatchdog)
        }
        if case .askingQuestion = newState { mcqVoiceMatchedKey = nil } else {
            // F3: typing belongs to the question it was opened on.
            quizTimersController.endTypingHold()
        }
        // #122: "action landed" signal — a matched glow clears as soon as the
        // min-display floor allows once the screen visibly changed.
        voiceCommandCoordinator.noteQuizStateChangedForFeedback()

        // Sentry: tag + context + breadcrumb (metadata only — no transcripts/PII)
        let questionId = currentQuestion?.id
        let questionCategory = currentQuestion?.category
        let answered = questionsAnswered
        if SentrySDK.isEnabled {
            SentrySDK.configureScope { scope in
                scope.setTag(value: to, key: "quiz.state")
                if let qid = questionId {
                    var ctx: [String: Any] = [
                        "questionId": qid,
                        "index": answered,
                    ]
                    if let cat = questionCategory { ctx["category"] = cat }
                    scope.setContext(value: ctx, key: "quiz.current")
                }
            }
        }
        let crumb = Breadcrumb(level: .info, category: "quiz.transition")
        crumb.message = "\(from) → \(to) (caller: \(caller))"
        SentryBreadcrumb.add(crumb)
        // #178: breadcrumbs only ship with an event; a quiz that silently stalls
        // raises none, so the last transition before the stall was invisible.
        SentryLog.info("quiz state", category: .quiz, attributes: [
            "from": from, "to": to, "caller": caller, "index": answered,
            "attempt": currentAttempt.description,
        ])
        attemptLedger.record(.state, "\(from)→\(to)", caller)
        verifyQuizInvariants(after: caller)

        return true
    }

    // MARK: - Attempt ownership (#186 step 1)

    /// The attempt every async result must still own before it writes state —
    /// see `AttemptLedger`.
    var currentAttempt: AttemptID { attemptLedger.current }

    /// States the quiz must never be in, checked after every transition and
    /// whenever the confirmation sheet opens. Reported through the ledger
    /// (Sentry in every build, a stop in DEBUG app runs).
    func verifyQuizInvariants(after context: String) {
        recordingCoordinator.verifyConfirmationInvariants(after: context)
        if case let .showingResult(question, _) = quizState, question.id != currentQuestion?.id {
            attemptLedger.reportInvariantViolation(
                "result belongs to the current question",
                "result=\(question.id) current=\(currentQuestion?.id ?? "-") at \(context)"
            )
        }
    }

    // MARK: - Re-entrancy Guards

    /// Simple Bool flag to prevent concurrent handleQuizResponse calls.
    /// Safe because this class is @MainActor — all access is serialized on the main thread.
    var isProcessingResponse = false

    /// Simple Bool flag to prevent concurrent proceedToNextQuestion calls (#100).
    /// Safe because this class is @MainActor — all access is serialized on the main thread.
    private var isAdvancing = false

    /// #240.9: the monthly limit ended this round on its last answer. The
    /// verdict and the end of the round show first; the paywall follows.
    var roundEndQuotaLimit: QuotaLimitError?

    /// #186 step 1: owner of the current `AttemptID` — replaces the #79
    /// `submissionEpoch`, which only the committed-voice-transcript path ever
    /// checked. Every submission-initiating path (`resubmitAnswer`,
    /// `submitMCQAnswer`, `skipQuestion`, a new recording, cancel, re-record)
    /// begins a new attempt before its first `await`, and every async result
    /// checks the attempt it captured before it writes state. Shared with the
    /// child coordinators like `taskBag`; internal for tests.
    let attemptLedger: AttemptLedger

    /// Single-flight guard for `resubmitAnswer` (#79): the typed-answer TextField's
    /// `.onSubmit` and its send button can both fire, and both call `resubmitAnswer`.
    /// Held for the whole submission via `defer` so exactly one proceeds. Does not
    /// gate the `confirmAnswer` voice entry (still a single call site).
    var isSubmittingAnswer = false

    /// Single-flight guard for `startNewQuiz` (#110): "Try Again"/"Play Again" can be
    /// double-tapped before the first `createSession` resolves. Held for the whole
    /// flow via `defer` so exactly one session is created, mirroring `isSubmittingAnswer`.
    var isStarting = false

    /// #257.5: the start Home's Start button (tap or word) has under way, so a
    /// second word or tap in the same breath cannot start a second quiz.
    var homeStartTask: Task<Void, Never>?

    /// #257.5: what covers Home, for the spoken "Start" (`isHomeStartArmed`).
    /// A change re-syncs the command window at once, so a sheet coming up or
    /// Home leaving the screen stops the microphone in the same turn.
    var homeVoiceScreen = HomeVoiceScreenState() {
        didSet { if oldValue != homeVoiceScreen { homeVoiceScreenChanged() } }
    }

    /// #117: the pack buttons "Start" may press (`armedPackStart`).
    var packVoiceTargets: [PackVoiceScreen: PackVoiceTarget] = [:]

    // MARK: - Auto-Record State

    /// Whether auto-record is active for the current recording (for UI hints).
    /// Multi-writer cross-cluster flag (Recording *and* Timers write) — stays
    /// façade-resident (decision 4); children reach it via injected closures.
    @Published var isAutoRecording: Bool = false

    /// Whether question TTS is currently playing. The command listener is torn
    /// down during TTS and re-armed after (77.5 windowed lifecycle / the 1a19438
    /// self-trigger guard) — `currentCommandScreen` returns nil while this is true
    /// so the recognizer never hears its own playback. Internal for +CommandListener;
    /// AudioDeviceState writes it via injected closures (#113 T2, decision 4).
    var isPlayingQuestionTTS: Bool = false

    /// #208: the first question's read is about to start — set across the
    /// hardware settle before `playQuestionAudio` raises `isPlayingQuestionTTS`,
    /// so the bar does not flash a think state for those 100 ms.
    var isQuestionReadPending: Bool = false

    /// Bound on a tapped-answer submit (#178); tests shorten it.
    var submitTimeoutSeconds: Int = 30

    /// #179: last-resort bound on the whole `.processing`/`.skipping` pair, kept
    /// wider than `submitTimeoutSeconds` on purpose. The per-request timeouts are
    /// the first line of defence; this one only catches a submission whose owner
    /// is GONE — an orphaned Task, a confirmation sheet dismissed mid-flight, a
    /// return from the background — which no `catch` can reach. Tests shorten it.
    var stallWatchdogSeconds: TimeInterval = 35

    /// When the quiz entered the `.processing`/`.skipping` pair. The watchdog
    /// deadline is measured from here rather than from when its Task started, so
    /// time the app spent in the background counts against it (#179).
    /// Internal for tests.
    var stallEnteredAt: AnyClock<Duration>.Instant?

    /// Whether RESULT feedback TTS is currently playing (#119 root cause #3).
    /// The result screen transitions, arms the command window and only THEN
    /// plays feedback, so the recognizer was transcribing the app's own voice
    /// ("you said proud answer proud" in the build-33 field data). Separate from
    /// `isPlayingQuestionTTS` because that flag also drives barge-in, the replay
    /// re-entrancy guard and the earcon funnel — this one only closes the
    /// command window. AudioDeviceState writes it via an injected closure.
    var isPlayingFeedbackTTS: Bool = false

    /// #184 track D: the recognised voice answer being read back on the
    /// confirmation sheet. App TTS like the other two — closes the command
    /// window for its duration. RecordingCoordinator writes it via a closure.
    var isPlayingAnswerReadBack: Bool = false

    /// ANY app TTS playback — the command window's self-trigger guard (#119).
    var isPlayingAnyTTS: Bool { isPlayingQuestionTTS || isPlayingFeedbackTTS || isPlayingAnswerReadBack }

    /// The option key matched by voice on an MCQ question (nil between questions).
    /// Drives the `selected` highlight in MCQOptionPicker without waiting for tap.
    @Published var mcqVoiceMatchedKey: String?

    /// Whether a scene the driver is looking at is foreground-active: the phone
    /// window, or the CarPlay screen (#97 — CarPlay support), which keeps the
    /// quiz live while the phone itself is locked. The two flags are flipped
    /// synchronously by `handleScenePhase(_:)` / `handleCarPlayScene(foreground:)`
    /// BEFORE any teardown so a racing `refreshCommandWindow()` or a post-TTS
    /// `startSilenceDetectionListening()` can never re-arm the mic mid-transition
    /// to background (mic-in-background fix). `currentCommandScreen` returns nil
    /// while this is false. The child sub-objects read it via injected closures.
    var isAppForeground: Bool { isPhoneSceneForeground || isCarPlaySceneForeground }
    var isPhoneSceneForeground = true
    var isCarPlaySceneForeground = false

    // MARK: - Dependencies

    let networkService: NetworkServiceProtocol
    let audioService: AudioServiceProtocol
    let persistenceStore: PersistenceStoreProtocol
    let silenceDetectionService: SilenceDetectionServiceProtocol

    /// The one clock every timer, backoff and deadline on the quiz path runs on
    /// (#180 track A) — handed to each child so a test drives them all at once.
    let clock: AnyClock<Duration>

    /// The audio-hardware settles (before a question read, the barge-in pause)
    /// stay on real time by design — a parked test clock must not hold the
    /// quiz there (#180 track A). #186 step 2: the seeded sequence harness
    /// points this at its test clock too, because a wait it cannot drive is a
    /// wait whose end it cannot order, and a replayed seed must interleave
    /// exactly as it did the first time.
    var settleClock: AnyClock<Duration> = .continuous

    /// Language-neutral earcon player (#77, task 77.10). A settable property (not
    /// an init param) so the ~15 existing call sites are untouched and tests can
    /// inject a `MockEarconPlayer`. Cues route through `emitEarcon(_:)`, which
    /// suppresses them during question TTS.
    var earconPlayer: EarconPlaying = SystemEarconPlayer.shared

    /// Product analytics (#51) — see `QuizViewModel+Analytics`.
    let analytics: AnalyticsClient
    /// #204.9: the server's voice-settings experiment (AppState reads it from
    /// `AppConfigStore`), and the store that assigns it per quiz round.
    let voiceExperimentConfig: @MainActor () -> VoiceExperimentConfig?
    let voiceExperiment: VoiceExperimentStore
    /// #232: the server switch for sharing a quiz by link (AppState reads it
    /// from `AppConfigStore`); every sharing surface hides while it is off.
    let sharedQuizEnabled: @MainActor () -> Bool

    /// #197: sends saved car recordings to the backend; kicked, never awaited.
    let answerRecordingUploader: AnswerRecordingUploading?
    /// #263.8: sends the read-out diagnostic's clips (`ReadoutRecorder`).
    let readoutRecordingUploader: AnswerRecordingUploading?

    private var cancellables = Set<AnyCancellable>()

    /// Entitlement/usage/paywall slice owner (#113 T1). The façade owns the
    /// child, re-publishes its `objectWillChange`, and re-exposes the slice
    /// via the forwarding accessors above (decision 2) — views never bind it
    /// directly.
    let entitlementReconciler: EntitlementReconciler

    /// Audio slice owner (#113 T2): device management, audio-mode switching,
    /// the silence-detection choke points, and TTS/feedback playback. The
    /// façade owns the child, re-publishes its `objectWillChange`, and
    /// re-exposes the slice via the forwarding accessors above (decision 2).
    /// `lazy` so the injected closures can capture `self` weakly — built by
    /// `makeAudioDeviceState()` on first touch (the `init` re-publish sink).
    private(set) lazy var audioDeviceState: AudioDeviceState = makeAudioDeviceState()

    /// Voice-command slice owner (#113 T3): capture phase, recognizer
    /// availability mirror, listening window + consumer + routing, and the
    /// skip undo-window. The façade owns the child, re-publishes its
    /// `objectWillChange`, and re-exposes the view-facing slice via the
    /// forwarding accessors above (decision 2). `lazy` so the injected
    /// closures can capture `self` weakly — built by
    /// `makeVoiceCommandCoordinator()` on first touch (the `init` re-publish sink).
    private(set) lazy var voiceCommandCoordinator: VoiceCommandCoordinator = makeVoiceCommandCoordinator()

    /// #257.4: the Home Voice tile's permission flow (`makeHomeVoicePermission`).
    private(set) lazy var homeVoicePermission: HomeVoicePermission = makeHomeVoicePermission()

    /// Timer slice owner (#113 T4): the countdown/pause state + every timer
    /// start/cancel. The façade owns the child, re-publishes its
    /// `objectWillChange`, and re-exposes the slice via the forwarding
    /// accessors above (decision 2). `lazy` so the injected closures can
    /// capture `self` weakly — built by `makeQuizTimersController()` on
    /// first touch (the `init` re-publish sink).
    private(set) lazy var quizTimersController: QuizTimersController = makeQuizTimersController()

    /// Recording + confirmation slice owner (#113 T5): capture lifecycle,
    /// submission, and answer confirmation. The façade owns
    /// the child, re-publishes its `objectWillChange`, and re-exposes the
    /// slice via the forwarding accessors above (decision 2). `lazy` so the
    /// injected closures can capture `self` weakly — built by
    /// `makeRecordingCoordinator()` on first touch (the `init` re-publish sink).
    private(set) lazy var recordingCoordinator: RecordingCoordinator = makeRecordingCoordinator()

    /// Single owner for every long-lived `Task` this view model spawns.
    /// Each call site stores its task under a `TaskKey`; `resetState()` calls
    /// `cancelAll()` instead of duplicating ten cancel-and-nil lines.
    let taskBag = TaskBag() // shared with the child sub-objects as their decision-4 register/cancel handle

    // Whether the current recording is a re-record (bypasses all timers) —
    // multi-writer cross-cluster flag (decision 4): written by
    // RecordingCoordinator, read by QuizTimersController/AudioDeviceState,
    // all via injected closures
    var isRerecording: Bool = false

    // Next question data (from response, displayed after showing results)
    private var nextQuestionAudioUrl: String?
    private(set) var nextQuestion: Question?

    /// #182: the last server response said the next question is not ready yet
    /// (the custom pack is still generating). Read by the advance path, which
    /// then parks the quiz in `.awaitingQuestion` and polls instead of finishing.
    private var awaitingNextQuestion = false

    /// Gap between `next-question` polls when the server still reports
    /// "awaiting", in seconds. The server itself long-polls ~8 s, so this is
    /// only the breath between holds. Instance-settable so tests don't wait.
    var awaitingQuestionPollIntervalSeconds: TimeInterval = 1

    /// Consecutive `next-question` network failures tolerated before the quiz
    /// gives up with `.error`. A blip on cellular must not kill a set the player
    /// is in the middle of; a sustained outage must not spin forever.
    static let maxAwaitingQuestionPollErrors = 5

    /// #188 G1/G3: the error / set-end screen's spoken line has played (and,
    /// at the set end, the quiet session is up), so that screen may listen.
    /// Any state change drops it (`transition`).
    var quizEndCommandsArmed = false
    /// #243 decision 5: this round end's line has been started — once per
    /// round end, also when the recap's summary read delays it. Any state
    /// change drops it (`transition`).
    var roundEndLineStarted = false

    /// #243.8: the result waits for "next" and its verdict has ended, so the
    /// result screen may listen for "next". Any state change drops it.
    var resultNextCommandArmed = false

    /// #188 G1: the error line, synthesized while the quiz could still reach
    /// the server — the network is usually what just failed. Keyed by text.
    var prefetchedPromptAudio: [String: Data] = [:]

    // MARK: - Initialization

    init(
        networkService: NetworkServiceProtocol,
        audioService: AudioServiceProtocol,
        persistenceStore: PersistenceStoreProtocol,
        silenceDetectionService: SilenceDetectionServiceProtocol = SilenceDetectionService(),
        isLocallyEntitled: @escaping @MainActor () -> Bool = { false },
        clock: AnyClock<Duration> = .continuous,
        flightRecorder: QuizFlightRecorder = .shared,
        analytics: AnalyticsClient = NoopAnalyticsClient(),
        answerRecordingUploader: AnswerRecordingUploading? = nil,
        readoutRecordingUploader: AnswerRecordingUploading? = nil,
        voiceExperimentConfig: @escaping @MainActor () -> VoiceExperimentConfig? = { nil },
        voiceExperiment: VoiceExperimentStore = .shared,
        sharedQuizEnabled: @escaping @MainActor () -> Bool = { false }
    ) {
        self.networkService = networkService
        self.sharedQuizEnabled = sharedQuizEnabled
        self.analytics = analytics
        self.voiceExperimentConfig = voiceExperimentConfig
        self.voiceExperiment = voiceExperiment
        self.answerRecordingUploader = answerRecordingUploader
        self.readoutRecordingUploader = readoutRecordingUploader
        self.audioService = audioService
        self.persistenceStore = persistenceStore
        self.silenceDetectionService = silenceDetectionService
        self.clock = clock
        // The app keeps one black box; the #186 sequence harness gives each run
        // its own so a failing seed prints only its own input trail.
        attemptLedger = AttemptLedger(recorder: flightRecorder, clock: clock)
        // #113 T1: the entitlement/usage/paywall slice lives in its own child;
        // its init fires the launch reconcile (#102 finding 1) — single-flight,
        // bounded backoff, failure logged only (server stays source of truth).
        entitlementReconciler = EntitlementReconciler(
            networkService: networkService,
            isLocallyEntitled: isLocallyEntitled,
            clock: clock
        )

        // #67 Part A: recover from a phone-call/Siri interruption that tears down
        // the recording — leave .recording so no recording is stranded after
        // the call.
        self.audioService.onInterruptionBegan = { [weak self] in
            self?.attemptLedger.record(.route, "audioInterruption.began")
            self?.recordingCoordinator.handleAudioInterruption()
        }

        // #185 track C: a device change (the car connecting or leaving) may make
        // the live listener's voice processing wrong for the new route.
        self.audioService.onRouteChange = { [weak self] change in
            // #186 step 1: route changes belong in the quiz's input trail.
            self?.attemptLedger.record(
                .route,
                "routeChange.\(AudioService.routeChangeReasonName(change.reason))",
                "\(change.previousOutputPort)→\(change.outputPort) vp=\(change.voiceProcessingMode.rawValue)"
            )
            // #204.9: the AEC guard of the voice-settings experiment.
            if let event = self?.voiceExperiment.handleRouteChange(change) {
                self?.trackAnalytics(event)
            }
            Task { await self?.audioDeviceState.handleAudioRouteChange(change) }
        }

        // Load saved settings and stats
        settings = persistenceStore.loadSettings()
        quizStats = persistenceStore.loadStats()

        // Auto-persist settings whenever they change
        $settings
            .dropFirst() // Skip the initial value replayed by @Published
            .removeDuplicates() // Only persist actual changes (QuizSettings is Equatable)
            .sink { [persistenceStore] in persistenceStore.saveSettings($0) }
            .store(in: &cancellables)

        // #242: the last extra list the server answered names a saved pick
        // until the next fetch arrives.
        extraCatalog = persistenceStore.loadExtraCategories()

        // #236: the family mode is remembered across launches (founder 2026-11-18).
        familySettings = persistenceStore.loadFamilySettings()
        $familySettings
            .dropFirst()
            .removeDuplicates()
            .sink { [persistenceStore] in persistenceStore.saveFamilySettings($0) }
            .store(in: &cancellables)

        // Re-publish child slice changes so views bound to the façade
        // re-render (#113 decision 2 — views keep @ObservedObject QuizViewModel).
        entitlementReconciler.objectWillChange
            .sink { [weak self] in self?.objectWillChange.send() }
            .store(in: &cancellables)
        audioDeviceState.objectWillChange
            .sink { [weak self] in self?.objectWillChange.send() }
            .store(in: &cancellables)
        voiceCommandCoordinator.objectWillChange
            .sink { [weak self] in self?.objectWillChange.send() }
            .store(in: &cancellables)
        quizTimersController.objectWillChange
            .sink { [weak self] in self?.objectWillChange.send() }
            .store(in: &cancellables)
        recordingCoordinator.objectWillChange
            .sink { [weak self] in self?.objectWillChange.send() }
            .store(in: &cancellables)

        attemptLedger.stateLabel = { [weak self] in self?.quizState.label ?? "-" }
    }

    /// #113 T2: builds the audio child. Every closure captures the façade
    /// weakly — the child is façade-owned so `self` outlives it; `weak` just
    /// breaks the ownership cycle (façade → child → closure → façade). Each
    /// closure is the minimal scoped read/write of decision 4 — never a vm ref.
    private func makeAudioDeviceState() -> AudioDeviceState {
        let state = AudioDeviceState(
            audioService: audioService,
            networkService: networkService,
            silenceDetectionService: silenceDetectionService,
            taskBag: taskBag,
            attemptLedger: attemptLedger,
            settings: { [weak self] in self?.settings ?? .default },
            currentSession: { [weak self] in self?.currentSession },
            setAudioMode: { [weak self] in self?.settings.audioMode = $0 },
            setPreferredInputDeviceId: { [weak self] in self?.settings.preferredInputDeviceId = $0 },
            // #208: the quiz header's mute IS the persisted preference (see `isAudioMuted`).
            isMuted: { [weak self] in self?.isAudioMuted ?? false },
            setMuted: { [weak self] in self?.settings.isMuted = $0 },
            isAskingQuestion: { [weak self] in self?.quizState == .askingQuestion },
            isAnswerInProgress: { [weak self] in
                self?.quizState == .recording || self?.quizState == .processing
            },
            isRerecording: { [weak self] in self?.isRerecording ?? false },
            isPlayingQuestionTTS: { [weak self] in self?.isPlayingQuestionTTS ?? false },
            // #149: the capture/window policy lives on the voice-command child,
            // reached as closures so the audio child keeps no reference to it.
            mayCaptureAudio: { [weak self] in self?.voiceCommandCoordinator.mayCaptureAudio ?? false },
            isCommandWindowOpen: { [weak self] in self?.voiceCommandCoordinator.currentCommandScreen != nil },
            // #189 H2: see `AudioDeviceState.answerRecordingOwnsListener`.
            answerRecordingOwnsListener: { [weak self] in
                guard let self else { return false }
                return self.quizState == .recording && !self.isPaused
            },
            setPlayingQuestionTTS: { [weak self] in self?.isPlayingQuestionTTS = $0 },
            setPlayingFeedbackTTS: { [weak self] in self?.isPlayingFeedbackTTS = $0 },
            currentQuestionAudioUrl: { [weak self] in self?.recordingCoordinator.currentQuestionAudioUrl },
            setCurrentQuestionAudioUrl: { [weak self] in self?.recordingCoordinator.currentQuestionAudioUrl = $0 },
            setErrorMessage: { [weak self] in self?.errorMessage = $0 },
            onBargeIn: { [weak self] in await self?.handleBargeIn() },
            startCommandConsumer: { [weak self] in self?.voiceCommandCoordinator.startCommandConsumer() },
            stopCommandConsumer: { [weak self] in self?.voiceCommandCoordinator.stopCommandConsumer() },
            startThinkingTimeCountdown: { [weak self] afterSilentRead in
                guard let self else { return }
                // #208.7: a "next" said over the read skips at once; the read's
                // tail must not start the think window on the way out.
                guard self.quizState == .askingQuestion else { return }
                // #256: the same guards as every other start of the window
                // (silent mode, voice used up, the Plus alert) and the latency
                // window live in `startRecordingOrTimer`.
                self.startRecordingOrTimer(afterSilentRead: afterSilentRead)
            },
            beginQuestionRead: { [weak self] in self?.voiceCommandCoordinator.beginQuestionRead() ?? false },
            endQuestionRead: { [weak self] in self?.voiceCommandCoordinator.endQuestionRead() },
            isListenerKeptThroughRead: { [weak self] in self?.voiceCommandCoordinator.listenerKeptThroughRead ?? false },
            thinkLineFollowsRead: { [weak self] in self?.thinkLineFollowsRead ?? false },
            questionReadFailed: { [weak self] in self?.trackAnalytics(.readAloudFailed(target: .question)) },
            questionHeard: { [weak self] in self?.noteQuestionHeard() },
            replaceUnheardQuestion: { [weak self] in await self?.replaceUnheardSoundQuestion() ?? false }
        )
        state.readoutRecorder = ReadoutRecorder(
            isEnabled: { [weak self] in
                guard let self else { return false }
                return VoicePipelineFlags.recordDuringReadout && isAppForeground && !isSilentMode
            },
            uploader: readoutRecordingUploader,
            context: { [weak self] in
                ReadoutContext(
                    language: self?.currentSession?.language ?? self?.settings.language ?? "",
                    sessionId: self?.currentSession?.id,
                    questionId: self?.currentQuestion?.id,
                    questionText: self?.currentQuestion?.question,
                    options: self?.currentQuestion?.possibleAnswers
                )
            }
        )
        return state
    }

    /// #113 T3: builds the voice-command child. Every closure captures the
    /// façade weakly — the child is façade-owned so `self` outlives it; `weak`
    /// just breaks the ownership cycle (façade → child → closure → façade).
    /// Each closure is the minimal scoped read/write of decision 4 — never a
    /// vm ref. The recording fan-out targets point at RecordingCoordinator
    /// per the cross-child-via-façade pattern (#113 T5).
    private func makeVoiceCommandCoordinator() -> VoiceCommandCoordinator {
        VoiceCommandCoordinator(
            silenceDetectionService: silenceDetectionService,
            taskBag: taskBag,
            attemptLedger: attemptLedger,
            clock: clock,
            // Silent mode turns the commands off here (`audioSettings`).
            settings: { [weak self] in self?.audioSettings ?? .default },
            currentSession: { [weak self] in self?.currentSession },
            isAppForeground: { [weak self] in self?.isAppForeground ?? false },
            isPlayingTTS: { [weak self] in self?.isPlayingAnyTTS ?? false },
            quizState: { [weak self] in self?.quizState ?? .idle },
            isQuizPaused: { [weak self] in
                // #173: a toolbar pause can now be entered from the question
                // screen too, so the mic gate widened past the sheet. The result
                // screen is the one paused state that keeps listening.
                self?.isPaused == true && self?.quizState.isShowingResult == false
            },
            startSilenceDetectionListening: { [weak self] in await self?.audioDeviceState.startSilenceDetectionListening() },
            stopSilenceDetectionListening: { [weak self] in self?.audioDeviceState.stopSilenceDetectionListening() },
            configureQuietListeningSession: { [weak self] in
                // #208.5: the quiet session runs without voice processing. Set
                // before the switch suspends, so a quiz started meanwhile
                // (which allows it again) is not overridden (CARQUIZ-X).
                self?.silenceDetectionService.voiceProcessingAllowed = false
                // Failure is non-fatal: the listener still arms; worst case the
                // session keeps its previous category (logged in AudioService).
                try? await self?.audioService.setupQuietListeningSession()
            },
            emitEarcon: { [weak self] in self?.emitEarcon($0) },
            // #257.5, #117: the spoken "start" presses the visible Start button.
            startNewQuiz: { [weak self] in self?.startByVoice() },
            startRecording: { [weak self] in await self?.recordingCoordinator.startRecording(trigger: .voiceCommand) },
            repeatQuestion: { [weak self] in await self?.repeatQuestion() },
            skipQuestion: { [weak self] in await self?.submitSkip() },
            confirmAnswer: { [weak self] in await self?.recordingCoordinator.confirmAnswer() },
            rerecordAnswer: { [weak self] in self?.recordingCoordinator.rerecordAnswer() },
            isNoAnswerSheet: { [weak self] in
                self?.recordingCoordinator.showAnswerConfirmation == true
                    && self?.recordingCoordinator.noAnswerCaptured == true
            },
            noteConfirmationSpeech: { [weak self] in self?.recordingCoordinator.holdCountdownForSpeech() },
            noteConfirmationUtteranceEnded: { [weak self] in
                self?.recordingCoordinator.handleConfirmationUtterance($0)
            },
            continueToNext: { [weak self] in self?.advanceFromResult() },
            cancelThinkingTime: { [weak self] in self?.quizTimersController.cancelThinkingTime() },
            quizEndCommandsArmed: { [weak self] in self?.quizEndCommandsArmed ?? false },
            resultNextCommandArmed: { [weak self] in self?.resultNextCommandArmed ?? false },
            retryFromError: { [weak self] in await self?.retryFromErrorByVoice() },
            playAgain: { [weak self] in self?.playAgainFromRoundEnd() },
            goHome: { [weak self] in self?.resetToHome() },
            trackAnalytics: { [weak self] in self?.trackAnalytics($0) },
            isReadingQuestionAloud: { [weak self] in
                guard let self else { return false }
                return self.isPlayingQuestionTTS && !self.isPlayingFeedbackTTS && !self.isPlayingAnswerReadBack
            },
            textBeingRead: { [weak self] in
                guard let question = self?.currentQuestion else { return nil }
                return ([question.question] + (question.possibleAnswers.map { Array($0.values) } ?? []))
                    .joined(separator: " ")
            },
            answerReadBack: { [weak self] in
                guard let recording = self?.recordingCoordinator, recording.showAnswerConfirmation else { return nil }
                return recording.readBackText
            },
            isHomeStartArmed: { [weak self] in self.map { $0.isHomeStartArmed || $0.armedPackStart != nil } ?? false },
            isCommandOffered: { [weak self] in self?.offersCommand($1, on: $0) ?? true }
        )
    }

    /// #113 T4: builds the timer child. Every closure captures the façade
    /// weakly — the child is façade-owned so `self` outlives it; `weak` just
    /// breaks the ownership cycle (façade → child → closure → façade). Each
    /// closure is the minimal scoped read/write of decision 4 — never a vm
    /// ref. The recording fan-out targets point at RecordingCoordinator
    /// per the cross-child-via-façade pattern (#113 T5).
    private func makeQuizTimersController() -> QuizTimersController {
        QuizTimersController(
            taskBag: taskBag,
            clock: clock,
            attemptLedger: attemptLedger,
            settings: { [weak self] in self?.settings ?? .default },
            thinkingTime: { [weak self] in self?.thinkWindowSeconds ?? QuizSettings.default.thinkingTime },
            quizState: { [weak self] in self?.quizState ?? .idle },
            setIsAutoRecording: { [weak self] in self?.isAutoRecording = $0 },
            showAnswerConfirmation: { [weak self] in self?.recordingCoordinator.showAnswerConfirmation ?? false },
            setAutoConfirmCountdown: { [weak self] in self?.recordingCoordinator.autoConfirmCountdown = $0 },
            startRecording: { [weak self] in await self?.recordingCoordinator.startRecording(trigger: .autoRecord) },
            stopRecordingAndSubmit: { [weak self] reason in await self?.recordingCoordinator.stopRecordingAndSubmit(reason: reason) },
            confirmAnswer: { [weak self] owner in await self?.recordingCoordinator.confirmAnswer(trigger: .autoConfirm(owner)) },
            proceedToNextQuestion: { [weak self] in await self?.proceedToNextQuestion() },
            announcePhase: { [weak self] cue in await self?.announcePhase(cue) },
            releasePromptMic: { [weak self] in self?.recordingCoordinator.releaseUnusedPromptHold() },
            deadlinePassed: { [weak self] in self?.quickDeadlinePassed() }
        )
    }

    /// #113 T5: builds the recording child. Every closure captures the façade
    /// weakly — the child is façade-owned so `self` outlives it; `weak` just
    /// breaks the ownership cycle (façade → child → closure → façade). Each
    /// closure is the minimal scoped read/write of decision 4 — never a vm ref.
    private func makeRecordingCoordinator() -> RecordingCoordinator {
        RecordingCoordinator(
            audioService: audioService,
            networkService: networkService,
            silenceDetectionService: silenceDetectionService,
            taskBag: taskBag,
            attemptLedger: attemptLedger,
            clock: clock,
            settings: { [weak self] in self?.settings ?? .default },
            quizState: { [weak self] in self?.quizState ?? .idle },
            isAppForeground: { [weak self] in self?.isAppForeground ?? false },
            currentQuestion: { [weak self] in self?.currentQuestion },
            currentSession: { [weak self] in self?.currentSession },
            isAutoRecording: { [weak self] in self?.isAutoRecording ?? false },
            setIsAutoRecording: { [weak self] in self?.isAutoRecording = $0 },
            setIsRerecording: { [weak self] in self?.isRerecording = $0 },
            setErrorMessage: { [weak self] in self?.errorMessage = $0 },
            setMcqVoiceMatchedKey: { [weak self] in self?.mcqVoiceMatchedKey = $0 },
            transition: { [weak self] state, caller in self?.transition(to: state, caller: caller) ?? false },
            setError: { [weak self] message, context, error in
                self?.setError(message: message, context: context, error: error)
            },
            handleError: { [weak self] error, context, fallback in
                await self?.handleError(error, context: context, fallbackMessage: fallback)
            },
            handleQuizResponse: { [weak self] response, owner in await self?.handleQuizResponse(response, owner: owner) },
            resubmitAnswer: { [weak self] answer, suppress, spoken in
                await self?.resubmitAnswer(answer, suppressAudio: suppress, spoken: spoken)
            },
            skipQuestion: { [weak self] in await self?.submitSkip() },
            emitEarcon: { [weak self] in self?.emitEarcon($0) },
            refreshCommandWindow: { [weak self] in self?.voiceCommandCoordinator.refreshCommandWindow() },
            armCommandWindow: { [weak self] in
                await self?.voiceCommandCoordinator.armCommandWindowReportingLive() ?? false
            },
            startAutoConfirmIfEnabled: { [weak self] in self?.quizTimersController.startAutoConfirmIfEnabled(window: $0) },
            cancelAutoConfirm: { [weak self] in self?.quizTimersController.cancelAutoConfirm() },
            clearPause: { [weak self] in self?.isPaused = false },
            isPaused: { [weak self] in self?.isPaused ?? false },
            cancelThinkingTime: { [weak self] in self?.quizTimersController.cancelThinkingTime() },
            startThinkingTime: { [weak self] in self?.startRecordingOrTimer() },
            startAutoStopRecordingTimer: { [weak self] duration, hardCap in
                guard let self else { return }
                // #253: a quick game with kids gives them longer to start speaking.
                quizTimersController.startAutoStopRecordingTimer(
                    duration: quickVoiceWindow(duration), hardCap: quickVoiceWindow(hardCap)
                )
            },
            armRecordingDeadAirCap: { [weak self] hardCap in
                guard let self else { return }
                quizTimersController.armRecordingDeadAirCap(quickVoiceWindow(hardCap))
            },
            cancelAutoStopRecordingTimer: { [weak self] in self?.quizTimersController.cancelAutoStopRecordingTimer() },
            onSpeechStarted: { [weak self] in
                guard let self else { return }
                quizTimersController.speechDetectedDuringRecording(
                    answerLimit: quickVoiceWindow(Config.answerAfterSpeechLimit)
                )
            },
            stopSilenceDetectionListening: { [weak self] in self?.audioDeviceState.stopSilenceDetectionListening() },
            closeCommandWindowKeepingEngine: { [weak self] in self?.audioDeviceState.closeCommandWindowKeepingEngine() },
            isMuted: { [weak self] in self?.isAudioMuted ?? false },
            setPlayingAnswerReadBack: { [weak self] in self?.isPlayingAnswerReadBack = $0 },
            isPlayingQuestionTTS: { [weak self] in self?.isPlayingQuestionTTS ?? false },
            stopQuestionReadOut: { [weak self] in await self?.stopQuestionReadOut() },
            trackAnalytics: { [weak self] in self?.trackAnalytics($0) },
            answerRecordingDecided: { [answerRecordingUploader] in answerRecordingUploader?.requestUpload() },
            isVoiceAllowanceSpent: { [weak self] in self?.isMicClosedForAnswers ?? false },
            voiceAllowanceSpent: { [weak self] in self?.noteVoiceAllowanceSpent($0) },
            isSilentMode: { [weak self] in self?.isSilentMode ?? false },
            takeNoAnswerOffer: { [persistenceStore] in
                defer { persistenceStore.incrementNoAnswerOfferHeardCount() }
                return PhasePrompt.noAnswerOffer(heardCount: persistenceStore.noAnswerOfferHeardCount)
            },
            isQuickGame: { [weak self] in self?.isQuickGame ?? false },
            playConfirmTip: { [weak self] in await self?.playConfirmTipIfDue() },
            quickTimeOut: { [weak self] in await self?.submitSkip(timedOut: true) }
        )
    }

    // MARK: - Quiz Flow

    /// Begins a quiz start as a cancellable `Task` — the Home button flips to a
    /// tappable "Cancel" affordance for the duration (see HomeView). Every
    /// `startNewQuiz` call site that a user can interrupt (Home, playPack,
    /// error-retry, voice "start") funnels through this so they share one
    /// cancel handle and the existing `isStarting` single-flight guard.
    /// Registered in the shared `taskBag` under `.quizStart` (like every other
    /// long-lived Task this façade owns) rather than a bare stored property:
    /// a fire-and-forget `Task` isn't cancelled just because nobody holds its
    /// handle, so an un-tracked one would keep running (and retrying its
    /// bounded backoff) past `resetState()`'s `taskBag.cancelAll()` teardown —
    /// this was a real regression, root-caused via a full-suite contention
    /// repro that showed the answer/thinking-timer tests running measurably
    /// slower (~13s vs. a low-single-digit-second baseline) under a leaked
    /// `beginQuizStart` runner competing for MainActor turns.
    @discardableResult
    func beginQuizStart(
        maxQuestions: Int? = nil,
        difficulty: String? = nil,
        language: String? = nil,
        pack: PackPlay? = nil,
        daily: DailyChallengeDay? = nil,
        shared: String? = nil,
        family: FamilyRound? = nil,
        skipAvailabilityCheck: Bool = false
    ) -> Task<Void, Never> {
        let task = Task {
            await startNewQuiz(maxQuestions: maxQuestions, difficulty: difficulty, language: language, pack: pack, daily: daily, shared: shared, family: family, skipAvailabilityCheck: skipAvailabilityCheck)
        }
        taskBag.add(task, key: .quizStart)
        return task
    }

    /// Cancels an in-flight quiz start (Home "Cancel" tap). `startNewQuiz`'s catch
    /// clause detects the cancellation and lands on `.idle` instead of the error
    /// screen; `isStarting`'s `defer` clears the single-flight guard.
    func cancelQuizStart() {
        taskBag.cancel(.quizStart)
    }

    /// Start a new quiz session
    /// `skipAvailabilityCheck` is set only by the "Start with N questions"
    /// button, which already knows the honest count — re-probing there would
    /// re-open the alert it just answered.
    /// `daily` (#205) plays that day's challenge: the server picks the
    /// questions and hands back the session (or, already played, the result).
    /// `shared` (#232) plays the quiz behind a friend's link token: the server
    /// builds the session from the link's questions.
    /// `family` (#236) plays one topic of one age band: the server picks the
    /// whole round (repeating played questions when it must), so there is no
    /// availability check, and the round is never a pack, link or daily one.
    func startNewQuiz(
        maxQuestions: Int? = nil,
        difficulty: String? = nil,
        language: String? = nil,
        pack: PackPlay? = nil,
        daily: DailyChallengeDay? = nil,
        shared: String? = nil,
        family: FamilyRound? = nil,
        skipAvailabilityCheck: Bool = false
    ) async {
        // #110: startNewQuiz is legal only from {.idle, .error, .finished} (cold
        // start, Try Again, Play Again). Check single-flight BEFORE the transition
        // attempt so a double-tap short-circuits without logging a spurious
        // rejected transition, then hold isStarting for the whole flow via defer,
        // mirroring isSubmittingAnswer (#79).
        guard !isStarting else { return }
        if let pack, offerRestartIfPlayedThrough(pack) { return }
        isStarting = true
        defer { isStarting = false }

        let entryPoint = QuizEntryPoint(packId: pack?.packId, startedFrom: quizState)
        guard transition(to: .startingQuiz) else { return }
        activePack = daily == nil && shared == nil ? pack : nil
        activeShare = shared.map { SharedQuizPlay(token: $0) }
        activeFamily = pack == nil && daily == nil && shared == nil ? family : nil
        sharedQuizNotice = nil
        packRestartOffer = nil
        errorMessage = nil
        #if DEBUG
            lastErrorDebugInfo = nil
        #endif
        isRerecording = false

        // Use provided parameters or fall back to settings
        let quizMaxQuestions = activeFamily?.roundSize ?? maxQuestions ?? settings.numberOfQuestions
        let quizDifficulty = difficulty ?? settings.difficulty
        // #168 DD14: a stored preference for a language that is no longer
        // servable degrades to the default rather than 422-ing the start call.
        let quizLanguage = Language.selectable(language ?? settings.language).id
        activeDaily = daily.map { DailyRound(day: $0, language: quizLanguage) }

        // #174: ask BEFORE promising a length. A set of 10 that ends after 3
        // (the corpus ran out of unseen questions and the backend quietly
        // finished the session) is the bug this prevents; the user gets the
        // honest count and decides. Packs are exempt — a pack is a closed,
        // paid, exactly-sized set, so there is nothing to under-deliver.
        var shortfall: QuestionShortfall?
        if pack == nil, daily == nil, shared == nil, activeFamily == nil, !skipAvailabilityCheck {
            do {
                shortfall = try await probeQuestionShortfall(
                    requestedCount: quizMaxQuestions,
                    difficulty: quizDifficulty,
                    language: quizLanguage,
                    requestedDifficulty: difficulty,
                    requestedLanguage: language
                )
            } catch {
                // Only the extra-category answers escape the probe (#242).
                extraCategoryUnavailable(error as? NetworkError ?? .invalidResponse)
                return
            }
        }
        if let shortfall {
            questionShortfall = shortfall
            transition(to: .idle)
            return
        }

        do {
            Logger.quiz.info("🎮 Starting new quiz: \(quizMaxQuestions, privacy: .public) questions, difficulty: \(quizDifficulty, privacy: .public), language: \(quizLanguage, privacy: .public)")

            // #200: a pack excludes only what this phone played of it, so each
            // play continues with the next unplayed questions; the library
            // excludes the global history.
            // #205: the server fixes the daily set, so it excludes nothing.
            let excludedIds = daily != nil || shared != nil ? []
                : pack.map { persistenceStore.playedPackQuestionIds(packId: $0.packId) }
                ?? persistenceStore.getExclusionList()

            // #205: the daily start comes first. Already played today, it
            // returns the result and no session: the round end shows it, and
            // nothing below (audio session, mic) is touched.
            var serverSession: QuizSession?
            if let daily {
                let result = try await withTransientStartRetry {
                    try await networkService.startDailyChallenge(date: daily.isoDate, language: quizLanguage)
                }
                activeDaily?.state = result.state
                guard let session = result.session else {
                    transition(to: .finished)
                    return
                }
                serverSession = session
            }
            // #232: the friend's session from the link. Played already (a
            // pack plays once) or gone: Home says so, no error screen.
            if let shared {
                // #235 F7: the sender's own link opens its comparison. Asked
                // under the start's spinner, so Home shows it and Cancel at once.
                if await isOwnSharedQuiz(token: shared) {
                    try Task.checkCancellation()
                    activeShare = nil
                    sharedQuizComparison = SharedQuizPlay(token: shared)
                    transition(to: .idle)
                    return
                }
                try Task.checkCancellation()
                let result = try await withTransientStartRetry {
                    try await networkService.startSharedQuiz(token: shared, displayName: PlayerNameStore().playerName(accountName: KeychainTokenStore().load()?.accountName))
                }
                // Cancelled while the answer was on its way: stay on Home (#235.2).
                try Task.checkCancellation()
                activeShare?.kind = result.kind
                guard let session = result.session else {
                    throw NetworkError.sharedQuizUnavailable(.alreadyPlayed)
                }
                serverSession = session
            }

            Logger.quiz.debug("🎮 Excluding \(excludedIds.count, privacy: .public) previously seen questions")

            // #171 (P0 — the first question was silent): tear the HOME command
            // listener down BEFORE the session is reconfigured and before the
            // first read. Its mic engine holds the input hardware, and
            // `transition(to: .startingQuiz)` only *schedules* the teardown
            // (`refreshCommandWindow` is fire-and-forget), so the session used to
            // be re-configured and re-activated underneath a live engine — the
            // first AVPlayer then stalled in `.waitingToPlayAtSpecifiedRate`, the
            // 5 s stall timer threw `playbackFailed` into Sentry only, and the
            // user got silence with the countdown already running. Questions 2+
            // never had this because `advanceToNextQuestionOrFinish` stops audio
            // and settles before it plays.
            audioDeviceState.stopSilenceDetectionListening()

            // #188 G7: onboarding's "Maybe later" leaves the mic undecided. Ask
            // here, the one moment before every mic user of the quiz (question
            // read, command listener, barge-in, recording), so iOS never raises
            // the prompt implicitly mid-question. The answer needs no keeping:
            // every recording reads the status itself, and a denied mic records
            // nothing and shows the mic-off note instead (#240).
            // The status check is synchronous on purpose: awaiting a nonisolated
            // helper hops off the main actor even when it does nothing, which
            // shifted the RS timing for every quiz start.
            // Silent mode never opens the mic, so it never asks for it.
            // #253: also the lazy ask for a player who skipped the setup or
            // answered "Audio mode: off" there, after the app's own
            // explanation (founder 2026-12-03).
            if audioService.microphonePermissionStatus == .undetermined, !isSilentMode {
                await explainMicrophone()
                try Task.checkCancellation()
                let granted = await audioService.requestMicrophonePermission()
                trackAnalytics(.micPermissionAsked(source: .quizStart, granted: granted))
            }

            // #204.9: this round's voice settings, before the session setup
            // applies the mic-capture switches and before the first mic opens.
            voiceExperiment.beginRound(config: voiceExperimentConfig(), routeGroup: .current)

            // #208.5: the quiz session is the one voice processing may run
            // under (the Home listener above was stopped without it).
            silenceDetectionService.voiceProcessingAllowed = true

            // Configure audio session with user's preferred mode. A silent
            // quiz plays and records nothing, so it leaves the player's own
            // audio (music, a podcast) untouched.
            if !isSilentMode {
                do {
                    try audioService.setupAudioSession(mode: selectedAudioMode)
                    let audioModeName = selectedAudioMode.name
                    Logger.audio.info("🎤 Audio session configured with \(audioModeName, privacy: .public)")
                } catch {
                    // Log error but continue - audio might still work
                    Logger.audio.warning("⚠️ Failed to configure audio session: \(error, privacy: .public)")
                }
            }

            // Create session with device ID for usage tracking.
            // Wrapped in a bounded transient retry: prod Fly machines auto-stop
            // to zero, so the first request after idle hits a cold start and
            // used to fail straight to the error screen (a warm second attempt
            // succeeds). createSession is a POST — a retry after a timeout can
            // theoretically orphan a session, but the retry stays bounded
            // (`TransientRetry.retryWindow`) and sessions expire, so the risk is
            // accepted.
            let session: QuizSession
            if let serverSession {
                session = serverSession
            } else {
                session = try await withTransientStartRetry {
                    try await networkService.createSession(
                        maxQuestions: quizMaxQuestions,
                        difficulty: quizDifficulty,
                        language: quizLanguage,
                        categories: activeFamily.map { [$0.topic] } ?? settings.categories,
                        userId: persistenceStore.deviceId,
                        includeImages: activeFamily == nil && settings.includeImageQuestions,
                        includeSounds: pack == nil && activeFamily == nil && settings.categories.isEmpty && readsQuestionsAloud,
                        skipLocalQuestions: !settings.includeLocalQuestions,
                        packId: pack?.packId,
                        ageBand: activeFamily?.band.rawValue
                    )
                }
            }

            currentSession = session
            persistenceStore.saveSession(id: session.id)
            prefetchErrorPrompt()

            // A fresh set starts with a fresh ledger. "Play Again" reaches here
            // WITHOUT resetState (it goes .finished → .startingQuiz), which had
            // been quietly accumulating the completion-breakdown tallies across
            // replays — the same hole the #132 E recap would fall into.
            sessionCorrectCount = 0
            sessionIncorrectCount = 0
            recapEntries = []
            clearAcceptedAnswers()

            // Start quiz and get first question with exclusion list
            let response = try await withTransientStartRetry {
                try await networkService.startQuiz(
                    sessionId: session.id,
                    excludedQuestionIds: excludedIds
                )
            }

            currentSession = response.session
            currentQuestion = response.currentQuestion
            // A set left from its result screen ("End quiz" → Play Again) can
            // carry its served-but-unshown question here; it must not count
            // against the new set's question number (`askedQuestionNumber`).
            nextQuestion = nil
            awaitingNextQuestion = response.awaitingQuestion
            trackQuizContext(entryPoint: entryPoint)
            thinkHintQuizOrdinal = quizStats.totalQuizzes + 1
            voiceTipProgress = VoiceTipProgress()
            if pack == nil, daily == nil, shared == nil, activeFamily == nil { trackExtraCategoryStart() }

            // #182: a pack whose first question is not persisted yet — wait for
            // it rather than dropping the player on an empty quiz screen.
            if response.currentQuestion == nil, response.awaitingQuestion {
                enterAwaitingQuestion()
                return
            }

            transition(to: .askingQuestion)

            recordServedLibraryQuestion(response.currentQuestion)
            markPackQuestionShown(response.currentQuestion)

            // Play question audio if available
            // (silence detection starts inside playQuestionAudio, after TTS finishes,
            //  to avoid AVAudioEngine + AVPlayer conflict that crashes SpeechAnalyzer)
            if let audioInfo = response.audio,
               let questionUrl = audioInfo.questionUrl
            {
                // #171: the same settle the Q2+ path gets before it plays — the
                // audio hardware must come up under the freshly configured
                // session before the first AVPlayer starts. Real time on
                // purpose (#180 track A): a hardware settle is not a quiz
                // timer, and a parked test clock must not hold the quiz here.
                isQuestionReadPending = !isAudioMuted
                try? await settleClock.sleep(for: .milliseconds(100))
                isQuestionReadPending = false
                await audioDeviceState.playQuestionAudio(from: questionUrl)
            } else {
                // No audio — start silence detection, then the think window
                // after a silent reading pause (#208).
                await audioDeviceState.startSilenceDetectionListening()
                startRecordingOrTimer(afterSilentRead: true)
            }

        } catch {
            // A cancelled start (Home "Cancel" tap) is not a failure — land back
            // on Home instead of the error screen. `.startingQuiz → .idle` is a
            // legal transition; `isStarting`'s `defer` above already clears the
            // single-flight guard on this exit.
            if error is CancellationError || (error as? URLError)?.code == .cancelled || Task.isCancelled {
                transition(to: .idle)
                return
            }

            if let pack, case .packExhausted? = error as? NetworkError, offerRestartAfterServerRanOut(pack) {
                return
            }

            if let failure = error as? NetworkError, failure.isExtraCategoryAnswer {
                extraCategoryUnavailable(failure)
                return
            }

            if let round = activeFamily, case .familyTopicEmpty? = error as? NetworkError {
                familyTopicWasEmpty(round)
                return
            }

            if let shared, case let .sharedQuizUnavailable(reason)? = error as? NetworkError {
                activeShare = nil
                if reason == .alreadyPlayed {
                    sharedQuizComparison = SharedQuizPlay(token: shared)
                } else {
                    sharedQuizNotice = reason.message
                }
                transition(to: .idle)
                return
            }

            await handleError(error, context: .initialization, fallbackMessage: String(localized: "Failed to start quiz", bundle: .interface, locale: .interface, comment: "Quiz could not be started; error detail is appended"))

            Logger.quiz.error("❌ Error starting quiz: \(error, privacy: .public)")
        }
    }

    // MARK: - Pre-flight corpus check (#174)

    /// Probes the backend for unseen questions and returns a shortfall when the
    /// corpus cannot cover `requestedCount`, or `nil` when the quiz may start.
    ///
    /// **Fails open.** A probe that errors returns `nil`: a network hiccup on an
    /// advisory check must never block a quiz that would have played fine. The
    /// worst case is the pre-#174 behaviour, which is exactly what this is
    /// degrading back to.
    private func probeQuestionShortfall(
        requestedCount: Int,
        difficulty: String,
        language: String,
        requestedDifficulty: String?,
        requestedLanguage: String?
    ) async throws -> QuestionShortfall? {
        do {
            let availability = try await networkService.questionAvailability(
                requestedCount: requestedCount,
                difficulty: difficulty,
                language: language,
                categories: settings.categories,
                includeImages: settings.includeImageQuestions,
                skipLocalQuestions: !settings.includeLocalQuestions,
                excludedQuestionIds: persistenceStore.getExclusionList()
            )
            guard !availability.sufficient else { return nil }
            let reason = availability.limitedBy ?? .corpus
            // #180 track C: an exhausted quota is not a shorter set. Let the
            // start run into the server's quota 429 — that path carries the
            // real `resets_at` into the paywall; an alert here would not.
            if reason == .quota, availability.available == 0 {
                Logger.quiz.info("🎯 Quota exhausted before start — deferring to the 429 paywall path")
                return nil
            }
            // #256: the voice-only limit has no question quota; a "questions
            // left this month" alert would name a limit the player does not have.
            if reason == .quota, usesVoiceOnlyLimit { return nil }
            Logger.quiz.info("🎯 \(reason == .quota ? "Quota" : "Corpus", privacy: .public) short: \(availability.available, privacy: .public) questions for \(requestedCount, privacy: .public) requested")
            return QuestionShortfall(
                available: availability.available,
                requested: requestedCount,
                categoryName: settings.categoryDisplayName(extras: extraCatalog),
                difficulty: requestedDifficulty,
                language: requestedLanguage,
                reason: reason
            )
        } catch {
            // #242: the server's word on an extra category is not an outage.
            if (error as? NetworkError)?.isExtraCategoryAnswer == true { throw error }
            Logger.quiz.warning("⚠️ Availability probe failed, starting anyway: \(error, privacy: .public)")
            return nil
        }
    }

    /// "Start with N questions" — plays the honest count so the progress label
    /// matches what the corpus can actually deliver. Takes the shortfall by
    /// value: SwiftUI clears `questionShortfall` as it dismisses the alert, so
    /// an action that re-read it could find nothing and silently do nothing.
    /// Goes through `beginQuizStart`, not `startNewQuiz`: a start the taskBag
    /// does not hold under `.quizStart` is invisible to Home's "Cancel" and to
    /// `resetState`'s `cancelAll`, so it would keep running past a teardown.
    @discardableResult
    func startWithAvailableQuestions(_ shortfall: QuestionShortfall) -> Task<Void, Never>? {
        guard shortfall.canStartShorter else { return nil }
        dismissQuestionShortfall()
        return beginQuizStart(
            maxQuestions: shortfall.available,
            difficulty: shortfall.difficulty,
            language: shortfall.language,
            skipAvailabilityCheck: true
        )
    }

    /// "Reset seen questions" — clears the client-side history the exclusion
    /// list is built from, then restarts the SAME quiz. Deliberately re-probes
    /// (no `skipAvailabilityCheck`): a fresh history usually unlocks the full
    /// corpus, but if the category is still too small the user must see that
    /// rather than be dropped into another short set.
    /// Registered under `.quizStart` for the same reason as
    /// `startWithAvailableQuestions`.
    @discardableResult
    func resetSeenQuestionsAndStart(_ shortfall: QuestionShortfall) -> Task<Void, Never> {
        dismissQuestionShortfall()
        resetQuestionHistory()
        return beginQuizStart(
            maxQuestions: shortfall.requested,
            difficulty: shortfall.difficulty,
            language: shortfall.language
        )
    }

    /// "Cancel" — and the setter behind the alert's `isPresented` binding.
    func dismissQuestionShortfall() {
        questionShortfall = nil
    }

    /// Runs a start-quiz network step with a bounded retry (`TransientRetry`:
    /// 1 s, 2 s, then 3 s apart, within a 24 s window) on transient failures only.
    /// Prod Fly machines auto-stop to zero (`min_machines_running=0`), so the
    /// first request after idle hits a cold start; a warm second attempt
    /// succeeds. On non-transient errors (or after the attempts are exhausted)
    /// the original error propagates to the existing `handleError` path
    /// unchanged. `internal` so a unit test can exercise the retry directly.
    func withTransientStartRetry<T>(_ operation: () async throws -> T) async throws -> T {
        try await withTransientRetry(label: "quiz start", operation)
    }

    /// #131 Track A: the same bounded retry, reusable by the SUBMIT paths (skip,
    /// typed answer). The policy itself lives in `TransientRetry` so
    /// `RecordingCoordinator`'s voice submit shares it without a back-pointer to
    /// the façade. `label` only names the operation in the log/Sentry breadcrumb.
    func withTransientRetry<T>(label: String, _ operation: () async throws -> T) async throws -> T {
        try await TransientRetry.run(label: label, clock: clock, operation)
    }

    /// #179 (founder TF 2026-09-14, finding 4): the submit paths' transient retry
    /// under ONE user-facing bound, the shape the voice submit has had since #131
    /// Track A. The timeout must wrap the WHOLE retry, never a single attempt:
    /// `URLError.timedOut` is itself classified transient, so a per-attempt bound
    /// would stack to 3 × `submitTimeoutSeconds` before anything reached the user.
    func withBoundedTransientRetry<T: Sendable>(
        label: String,
        _ operation: @escaping @Sendable () async throws -> T
    ) async throws -> T {
        let clock = clock
        return try await withUserFacingTimeout(seconds: submitTimeoutSeconds, clock: clock) {
            try await TransientRetry.run(label: label, clock: clock, operation)
        }
    }

    /// See `TransientRetry.isTransient` — kept as a forwarding alias so the
    /// existing start-path tests keep their vocabulary.
    nonisolated static func isTransientStartError(_ error: Error) -> Bool {
        TransientRetry.isTransient(error)
    }

    /// Set error state. Errors are surfaced via `errorMessage` and the
    /// `.error` state; #188 G1 (founder 2026-10-06) adds one short spoken line
    /// and the screen's voice commands, so a failure no longer needs a look.
    /// `error` is optional; when present it is formatted into `lastErrorDebugInfo` (DEBUG only)
    /// so `DebugErrorDetailsView` can show the full chain without parsing log files.
    /// `model` overrides the derived display model for failures whose copy/CTA
    /// can't be inferred from the error or context (e.g. history at capacity).
    func setError(message: String, context: ErrorContext, error: Error? = nil, model: AppErrorModel? = nil) { // internal for tests; RecordingCoordinator reaches it via an injected closure
        #if DEBUG
            lastErrorDebugInfo = error.map { Self.formatDebugError($0, displayMessage: message) }
        #endif
        activeErrorModel = model
            ?? error.map { AppErrorModel.from($0, context: context) }
            ?? AppErrorModel.from(context: context)
        guard transition(to: .error(message: message, context: context)) else { return }
        trackAnalytics(.errorShown(context: ErrorShownContext(context), kind: ErrorShownKind(error), question: questionScreenNumber))
        announceError()
    }

    /// Handle an error, detecting 429 daily limit and showing paywall instead of error state
    func handleError(_ error: Error, context: ErrorContext, fallbackMessage: String) async { // internal for tests; RecordingCoordinator reaches it via an injected closure
        // #189: the server already ended the set — its last answer was graded
        // before the driver confirmed it. That is the end of the set, not a
        // failure: TF 2026-09-29 showed "couldn't submit your answer" here.
        if case .sessionFinished? = error as? NetworkError {
            finishSetEndedByServer()
            return
        }
        if let networkError = error as? NetworkError,
           case let .quotaLimitReached(limitError) = networkError
        {
            if await finishRoundWithLastVerdict(limitError) { return }
            // `upgrade_available: false` means the server already knows the user
            // holds the only plan and spent its allowance: a resync cannot change
            // that, and "subscription just synced, try again" would loop forever.
            let entitlementConfirmed = limitError.upgradeAvailable
                ? await entitlementReconciler.resyncBeforePaywallIfLocallyEntitled()
                : false
            // #188 G2: the paywall used to end the quiz without a word — it
            // read as a crash at the wheel. One line first, then the sheet.
            if !entitlementConfirmed { await announceQuotaReached(upgradeAvailable: limitError.upgradeAvailable) }
            audioService.deactivateSession()
            if entitlementConfirmed {
                // #102 review follow-up: skip the paywall when the resync just
                // confirmed the user is entitled — ask them to retry instead.
                // (setError transitions to .error directly from the in-flight state.)
                setError(
                    message: String(localized: "Your subscription just synced. Please try again.", bundle: .interface, locale: .interface, comment: "Shown after a 429 quota error self-resolves via entitlement resync; user should retry their last action"),
                    context: context
                )
            } else {
                entitlementReconciler.presentQuotaPaywall(limitError)
                trackPaywallViewed(.quota)
                transition(to: .idle)
            }
        } else {
            setError(message: "\(fallbackMessage): \(error.localizedDescription)", context: context, error: error)
        }
    }

    #if DEBUG
        /// Render an Error into a multi-line block: display message, type, localized description,
        /// `String(reflecting:)` (exposes enum associated values like `NetworkError.serverError(statusCode:message:)`),
        /// and NSError domain/code/userInfo walk. Safe to call off the main actor.
        nonisolated static func formatDebugError(_ error: Error, displayMessage: String) -> String {
            var lines: [String] = []
            lines.append("Display: \(displayMessage)")
            lines.append("")
            lines.append("Type: \(type(of: error))")
            lines.append("Localized: \(error.localizedDescription)")
            lines.append("Reflecting: \(String(reflecting: error))")

            var current: NSError? = error as NSError
            var depth = 0
            while let ns = current, depth < 5 {
                lines.append("")
                lines.append("NSError[\(depth)] domain=\(ns.domain) code=\(ns.code)")
                if !ns.userInfo.isEmpty {
                    for (k, v) in ns.userInfo {
                        lines.append("  \(k): \(String(describing: v))")
                    }
                }
                current = ns.userInfo[NSUnderlyingErrorKey] as? NSError
                depth += 1
            }
            return lines.joined(separator: "\n")
        }
    #endif

    // MARK: - Entitlements / paywall — forwarded to EntitlementReconciler (#113 T1)

    /// Proactive paywall entry (#93) — see `EntitlementReconciler.presentPaywall`.
    /// `source` is the screen that offered it (#51).
    func presentPaywall(source: PaywallSource) {
        entitlementReconciler.presentPaywall()
        trackPaywallViewed(source)
    }

    /// Fetch current usage info — see `EntitlementReconciler.refreshUsage`.
    func refreshUsage() async {
        await entitlementReconciler.refreshUsage()
    }

    /// Post-purchase/restore sync — see `EntitlementReconciler.notifyPremiumPurchased`.
    /// (`StoreManager` relies on the returned entitlement flag.)
    @discardableResult
    func notifyPremiumPurchased() async -> Bool? {
        await entitlementReconciler.notifyPremiumPurchased()
    }

    // MARK: - Audio — forwarded to AudioDeviceState (#113 T2)

    // Permanent decision-2 forwards: every one has a verified View/app-target
    // caller (T8 census). Forwards that only MAIN or +ScenePhase called were
    // deleted in T8 — the façade calls `audioDeviceState.x()` directly instead.

    /// See `AudioDeviceState.canReplayAudio` (#59.5).
    var canReplayAudio: Bool { audioDeviceState.canReplayAudio }

    /// On-demand question replay — see `AudioDeviceState.replayQuestionAudio`.
    func replayQuestionAudio() async {
        await audioDeviceState.replayQuestionAudio()
    }

    /// See `AudioDeviceState.toggleMute` (founder bug 2026-07-11).
    func toggleMute() async {
        attemptLedger.record(.tap, "mute")
        await audioDeviceState.toggleMute()
    }

    /// See `AudioDeviceState.toggleAudioMode`.
    func toggleAudioMode() {
        audioDeviceState.toggleAudioMode()
    }

    /// See `AudioDeviceState.refreshAudioDevices`.
    func refreshAudioDevices() {
        audioDeviceState.refreshAudioDevices()
    }

    /// See `AudioDeviceState.setPreferredInputDevice(_:)`.
    func setPreferredInputDevice(_ device: AudioDevice?) {
        audioDeviceState.setPreferredInputDevice(device)
    }

    // MARK: - Recording — forwarded to RecordingCoordinator (#113 T5)

    // Permanent decision-2 forwards: every one has a verified View/app-target
    // caller (T8 census — QuestionView et al.). Façade- and +ScenePhase-only
    // forwards were deleted in T8; those call `recordingCoordinator.x()` direct.

    /// Mic-button entry — see `RecordingCoordinator.toggleRecording`.
    func toggleRecording() async {
        attemptLedger.record(.tap, "mic")
        await recordingCoordinator.toggleRecording()
    }

    /// See `RecordingCoordinator.confirmAnswer`.
    func confirmAnswer() async {
        attemptLedger.record(.tap, "confirm")
        await recordingCoordinator.confirmAnswer()
    }

    /// #185 (founder 2026-09-24): a manual record start during the question
    /// read-out stops it — the initial read or an on-demand replay alike.
    func stopQuestionReadOut() async {
        taskBag.cancel(.questionReplay)
        await audioDeviceState.stopAnyPlayingAudio()
        // The interrupted read's own tail clears this too, but only once it
        // runs again — the mic-live earcon and the capture gate must already
        // see the read-out as over.
        isPlayingQuestionTTS = false
    }

    /// See `RecordingCoordinator.beginEditingTranscript`.
    /// True from the pencil tap until confirm/cancel — the sheet uses it to keep
    /// the transcript branch up while the user empties the field mid-edit.
    var isEditingTranscript: Bool {
        recordingCoordinator.transcriptWasEdited
    }

    func beginEditingTranscript() {
        attemptLedger.record(.tap, "editTranscript")
        recordingCoordinator.beginEditingTranscript()
    }

    /// See `RecordingCoordinator.cancelEditingTranscript`.
    func cancelEditingTranscript() {
        recordingCoordinator.cancelEditingTranscript()
    }

    /// See `RecordingCoordinator.handleAnswerConfirmationDismissed`.
    func handleAnswerConfirmationDismissed() {
        recordingCoordinator.handleAnswerConfirmationDismissed()
    }

    /// See `RecordingCoordinator.rerecordAnswer` (#108A).
    func rerecordAnswer() {
        attemptLedger.record(.tap, "again")
        recordingCoordinator.rerecordAnswer()
    }

    /// See `RecordingCoordinator.cancelProcessing`.
    func cancelProcessing() {
        attemptLedger.record(.tap, "cancel")
        recordingCoordinator.cancelProcessing()
    }

    /// Handle barge-in: user spoke during TTS playback on external audio route.
    /// Stays façade-resident (not in AudioDeviceState) — it fans out into the
    /// recording + timer clusters; the child reaches it via the injected
    /// `onBargeIn` closure (decision 4).
    func handleBargeIn() async {
        guard quizState == .askingQuestion else { return }
        let owner = currentAttempt
        attemptLedger.record(.speech, "bargeIn")

        Logger.voice.info("🗣️ Barge-in triggered — stopping TTS and starting recording")

        // 1. Stop TTS immediately
        await audioDeviceState.stopAnyPlayingAudio()

        // 2. Clear barge-in activation so a re-fire isn't triggered by the
        //    teardown tail of TTS audio.
        silenceDetectionService.setTTSPlaybackActive(false)

        // 3. Wait for audio hardware to settle (real time on purpose — a
        //    hardware settle is not a quiz timer, #180 track A)
        try? await settleClock.sleep(for: .milliseconds(500))

        // 4. Guard again — state may have changed during sleep
        guard quizState == .askingQuestion, attemptLedger.ownsQuestion(owner, "bargeIn.start") else { return }

        // 5. Auto-start recording (same as post-TTS flow)
        isAutoRecording = true
        await recordingCoordinator.startRecording(trigger: .bargeIn)
    }

    /// Whether to retry with a new session (for initialization errors)
    var shouldRetryWithNewSession: Bool {
        if case let .error(_, context) = quizState {
            return context == .initialization
        }
        return false
    }

    /// Retry the last operation based on error context
    func retryLastOperation() async {
        guard case let .error(_, context) = quizState else { return }
        switch context {
        case .submission, .recording:
            // Return to question for re-recording or re-submission
            transition(to: .askingQuestion)
            errorMessage = nil
        default:
            // Fallback to starting new quiz — the same pack, if it was one (#200).
            await startNewQuiz(pack: activePack, daily: activeDaily?.day, shared: activeShare?.token, family: activeFamily)
        }
    }

    /// The error screen's Try Again: a failed start begins a fresh, tracked quiz
    /// start (cancellable from Home); anything else retries the failed step.
    @discardableResult
    func retryFromErrorScreen() -> Task<Void, Never> {
        if shouldRetryWithNewSession {
            // #232: a failed start from a link tries the same link again.
            if let activeShare { return beginQuizStart(shared: activeShare.token) }
            return playAgain()
        }
        return Task { await retryLastOperation() }
    }

    /// Rate the current question (1-5 stars)
    func rateQuestion(_ rating: Int) {
        guard let sessionId = currentSession?.id else { return }
        Task {
            try? await networkService.rateQuestion(sessionId: sessionId, rating: rating)
        }
    }

    /// Flag the current question as potentially incorrect
    func flagQuestion(reason: String? = nil) {
        guard let sessionId = currentSession?.id else { return }
        Task {
            try? await networkService.flagQuestion(sessionId: sessionId, reason: reason)
        }
    }

    /// Submit a multiple-choice answer directly (bypasses confirmation modal)
    ///
    /// Sends the answer **value** (e.g., "Paris") via the text input endpoint.
    /// The backend MCQ fast-path matches both keys and values, so this works
    /// regardless of whether the evaluator checks by key or value.
    func submitMCQAnswer(key _: String, value: String) async {
        // #110 Bug 4: a fresh MCQ answer is legal only while the question is open
        // (.askingQuestion) or being voice-answered (.recording). A delayed tap
        // submit can fire after its same-key voice twin already submitted and
        // moved the state on — and .showingResult → .processing is a legal
        // transition (owned by resubmitAnswer), so the transition guard below
        // cannot absorb that late duplicate by itself.
        guard quizState == .askingQuestion || quizState == .recording else { return }

        guard let sessionId = currentSession?.id else {
            errorMessage = String(localized: "No active session", bundle: .interface, locale: .interface, comment: "Inline error: no quiz session is currently active")
            return
        }

        // #79 → #186: a new attempt supersedes any suspended voice-transcript
        // handler, upload or prompt of the previous one.
        let attempt = attemptLedger.begin("submit.mcq")
        attemptLedger.record(.tap, "mcqOption")
        recordingCoordinator.cancelRetryPrompt()
        // #173: answering IS resuming — the same rule `confirmAnswer()` follows.
        // Without this a pause taken on the question screen rides through to
        // `.showingResult`, where `startAutoAdvanceCountdown`'s own `guard
        // !isPaused` silently kills auto-advance: the result arrives pre-paused
        // and the quiz stops moving hands-free.
        isPaused = false
        // #132: the option grid is on screen during the think phase now, so a tap
        // can land while the THINK countdown is still ticking. Without this the
        // chip keeps counting down over the processing screen for up to a second
        // and the thinking task still owns a pending auto-start of recording.
        quizTimersController.cancelThinkingTime()
        quizTimersController.cancelAutoStopRecordingTimer()
        // #186 step 2 (found by the sequence harness): a tap that answers while
        // the mic is open ends that recording, as a typed answer does
        // (`resubmitAnswer`). The answer capture used to stay armed through the
        // whole evaluation, and with voice commands off the mic stayed live.
        recordingCoordinator.cancelSilenceDetection()
        if quizState == .recording {
            recordingCoordinator.abandonAnswerCapture()
        }
        isAutoRecording = false
        // #79: a rejected transition means another submission already claimed
        // .processing (e.g. a double-tapped option) — bail instead of firing a
        // second concurrent submit.
        guard transition(to: .processing) else { return }
        errorMessage = nil

        // #178: a tap mid-read answers the question — stop reading it. Ordered
        // AFTER the transition so the interrupted read's retry path sees
        // `.processing` and stays silent instead of re-reading over the result.
        if isPlayingQuestionTTS {
            await audioDeviceState.stopAnyPlayingAudio()
        }

        let questionId = currentQuestion?.id // #133 1a: the tapped option answers THIS question
        trackAnswerSubmitted(.tap, questionId: questionId)
        SentryLog.info("answer submit", category: .network, attributes: [
            "kind": "mcq", "questionId": questionId ?? "none",
        ])
        let startedAt = ContinuousClock.now
        let elapsedMs = { Int((ContinuousClock.now - startedAt) / .milliseconds(1)) }
        do {
            // #178: same bounded wait as the voice submit — without it a wedged
            // request left the option spinner up with no way out (TF 2026-09-13).
            // #193 task 193.12: and the same transient retry, so a backend deploy
            // (~18 s restart) mid-drive costs a pause, not the tapped answer. Safe:
            // the submit is question-scoped idempotent (#133 1a).
            let audio = requestsSpokenAudio
            let response = try await withBoundedTransientRetry(label: "mcq answer submit") {
                try await self.networkService.submitTextInput(
                    sessionId: sessionId,
                    input: value,
                    audio: audio,
                    questionId: questionId
                )
            }
            await handleQuizResponse(response, owner: attempt)
            SentryLog.info("answer submit finished", category: .network, attributes: [
                "kind": "mcq", "questionId": questionId ?? "none", "elapsedMs": elapsedMs(),
                "state": quizState.label,
            ])
        } catch {
            SentryLog.error("answer submit failed", category: .network, attributes: [
                "kind": "mcq", "questionId": questionId ?? "none", "elapsedMs": elapsedMs(),
                "error": String(describing: error),
            ])
            guard attemptLedger.owns(attempt, "mcqSubmit.error") else { return }
            await handleError(error, context: .submission, fallbackMessage: String(localized: "Failed to submit answer", bundle: .interface, locale: .interface, comment: "Error prefix when submitting an answer fails; error detail is appended"))
        }
    }

    /// Resubmit an edited text answer. `spoken` = an unedited voice transcript
    /// confirmed on the sheet; typed and edited answers pass `false`.
    func resubmitAnswer(_ newAnswer: String, suppressAudio: Bool = false, spoken: Bool = false) async {
        // #79: single-flight — .onSubmit and the send button can both fire.
        // Held across the whole submission so exactly one proceeds.
        guard !isSubmittingAnswer else { return }
        isSubmittingAnswer = true
        defer { isSubmittingAnswer = false }

        // #240 audit: only a state that can hand the answer to `.processing`
        // may start a new attempt. A typed answer sent while a skip is in
        // flight (`.skipping`) used to begin one anyway, which stole the
        // skip's ownership: its response was dropped and the quiz sat in
        // `.skipping` until the 35 s watchdog said "Failed to skip question",
        // although the server had skipped it.
        guard quizState == .processing || quizState.validTransitions.contains(QuizState.processing.label) else {
            attemptLedger.record(.tap, "submit.text.refused", quizState.label)
            return
        }

        guard let sessionId = currentSession?.id else {
            errorMessage = String(localized: "No active session", bundle: .interface, locale: .interface, comment: "Inline error: no quiz session is currently active")
            return
        }

        // #79 → #186: a new attempt supersedes any suspended voice-transcript
        // handler, upload or prompt of the previous one.
        let attempt = attemptLedger.begin("submit.text")
        attemptLedger.markAnswerSent() // #186: a sent answer is final
        recordingCoordinator.cancelRetryPrompt()

        // A pause HOLDS the question read (#200). An answer ends the pause
        // without play, so the held clip must end with it — else the advance
        // that started that read stays suspended and "Next" is ignored on the
        // result (found by the sequence harness once the result stopped
        // listening, #224).
        if audioDeviceState.heldQuestionReadOut != nil {
            await audioDeviceState.stopAnyPlayingAudio()
        }

        // #79: a voice answer may be in flight with the confirmation sheet about
        // to appear. Dismiss the sheet + auto-confirm up front so the typed
        // answer wins and no stale voice sheet resurfaces.
        showAnswerConfirmation = false
        quizTimersController.cancelAutoConfirm()

        // Stop any in-flight voice machinery so the typed answer wins the race
        // against a silent auto-stop submission. Answer/thinking timers are left
        // running on purpose — they no-op once state ≠ .askingQuestion.
        taskBag.cancel(.voiceSubmission)
        quizTimersController.cancelAutoStopRecordingTimer()
        recordingCoordinator.cancelSilenceDetection()
        isAutoRecording = false
        recordingCoordinator.speechDetectedDuringAutoRecord = false
        // The answer capture is only ever live while .recording.
        if quizState == .recording {
            recordingCoordinator.abandonAnswerCapture()
        }

        // The voice upload already moved us to .processing; only transition
        // when called from a pre-modal state (e.g., still .recording). A rejected
        // transition (#79) means the state can't legally reach .processing — bail
        // rather than submit from a bad state.
        if quizState != .processing {
            guard transition(to: .processing) else { return }
        }
        errorMessage = nil

        do {
            Logger.network.info("✏️ Resubmitting edited answer: \(newAnswer, privacy: .public)")

            // #131 Track A: same bounded cold-wake retry as skip/start — only
            // failures that prove the request never reached application code
            // qualify, so the answer can never be counted twice.
            //
            // #133 1a: `currentQuestion` is still the ANSWERED question here — the
            // advance to the response's next question happens in
            // `advanceToNextQuestionOrFinish`, never in `handleQuizResponse` — so an
            // edited Whisper transcript re-grades the question the player actually
            // saw instead of being scored against the next one. Read ONCE outside
            // the retry closure: every attempt must carry the same id, or a retry
            // would grade a different question than the first attempt did.
            let answeredQuestionId = currentQuestion?.id
            trackAnswerSubmitted(spoken ? .voice : .typed, questionId: answeredQuestionId)
            let audio = !suppressAudio && requestsSpokenAudio
            // #179 finding 3: bounded, like the MCQ tap (#178) — a wedged confirm
            // used to leave the driver on a dead `.processing` screen forever.
            let response = try await withBoundedTransientRetry(label: "text answer submit") {
                try await self.networkService.submitTextInput(
                    sessionId: sessionId,
                    input: newAnswer,
                    audio: audio,
                    questionId: answeredQuestionId
                )
            }

            await handleQuizResponse(response, owner: attempt)

        } catch let NetworkError.answerNotCaptured(code, _) {
            // #185 track G: the server could not place the answer (an MCQ
            // transcript naming no option, or no answer in it) and graded
            // nothing — ask again like an empty answer, never an error screen.
            // Founder 2026-09-25: only a spoken answer reopens the mic; a typed
            // or edited one goes straight to Again / Skip.
            attemptLedger.record(.network, "textSubmit.400", code.rawValue)
            recordingCoordinator.handleTranscriptionFailure(
                owner: attempt,
                prompt: .retry(for: code, question: currentQuestion),
                allowAutoRetry: spoken,
                heardSpeech: true // a transcript was sent: the player was heard (#243.4)
            )
        } catch {
            guard attemptLedger.owns(attempt, "textSubmit.error") else { return }
            await handleError(error, context: .submission, fallbackMessage: String(localized: "Failed to resubmit answer", bundle: .interface, locale: .interface, comment: "Error prefix when resubmitting an edited answer fails; error detail is appended"))

            Logger.network.error("❌ Error resubmitting answer: \(error, privacy: .public)")
        }
    }

    /// The Skip button. #186 step 2: the tap goes into the black box so a
    /// field dump replays it; spoken skips and the Again/Skip sheet reach
    /// `submitSkip` through their own recorded inputs.
    func skipQuestion() async {
        attemptLedger.record(.tap, "skip")
        await submitSkip()
    }

    /// Skip the current question. `timedOut` (#253.1): a quick game's time ran
    /// out; the same request, counted as a wrong answer when it comes back.
    /// `unplayable` (#267): the app itself leaves a sound question it could not
    /// play, so it is not reported as the player's skip.
    func submitSkip(timedOut: Bool = false, unplayable: Bool = false) async {
        // A skip is legal only while the question is open (.askingQuestion) or is
        // being voice-answered (.recording) — mirroring submitMCQAnswer. The MCQ
        // Skip button stays enabled through the 1-3 s evaluation, and
        // .processing → .skipping is a legal transition, so without this guard an
        // impatient tap fired a SECOND /input for the same session: an extra
        // freemium quota unit, a duplicate recap row, and a question the backend
        // advanced past without ever showing it.
        guard quizState == .askingQuestion || quizState == .recording else { return }
        guard let sessionId = currentSession?.id else { return }

        // #79 → #186: a new attempt supersedes any suspended voice-transcript
        // handler, upload or prompt of the previous one.
        let attempt = attemptLedger.begin("submit.skip")
        // #173: skipping IS resuming — see `submitMCQAnswer`. A pause carried
        // onto the result screen would kill its auto-advance.
        isPaused = false
        quizTimersController.cancelThinkingTime()
        // #240 audit: a skip while the mic is open ends that recording, as an
        // MCQ tap does (#186 step 2). The MCQ Skip chip stays tappable while
        // recording, and the capture, its detection session and the engine
        // the recording started stayed live through the whole skip.
        quizTimersController.cancelAutoStopRecordingTimer()
        recordingCoordinator.cancelSilenceDetection()
        if quizState == .recording {
            recordingCoordinator.abandonAnswerCapture()
        }
        isAutoRecording = false

        // Claim .skipping before the first suspension point: a rejected transition
        // must abort the POST rather than skip from an illegal state, and a second
        // Skip tap during stopAnyPlayingAudio() then finds the state already moved
        // on (the state is the single-flight token, as in submitMCQAnswer).
        guard transition(to: .skipping) else { return }
        errorMessage = nil
        quickTimeoutQuestionId = timedOut ? currentQuestion?.id : nil
        unplayableQuestionId = unplayable ? currentQuestion?.id : nil
        if !unplayable {
            trackAnalytics(timedOut ? quickTimedOutEvent(draftSent: false) : .questionSkipped(quick: settings.quickGame))
        }

        // Stop any playing question audio immediately
        await audioDeviceState.stopAnyPlayingAudio()

        do {
            Logger.quiz.info("⏭️ Skipping current question")

            // #131 Track A: a staging cold wake used to surface OOPS on the first
            // Skip. A skip carries no user content, so re-sending it after a
            // connection-level failure or a 502/503 is safe.
            // #133 1a: skip THIS question, never the next one. Read once outside the
            // retry closure so every attempt skips the same question.
            let skippedQuestionId = currentQuestion?.id
            let audio = requestsSpokenAudio
            // #179 finding 4: bounded — an unanswered skip left the Skip spinner
            // turning and the Start button dead with no exit from `.skipping`.
            let response = try await withBoundedTransientRetry(label: "skip question") {
                try await self.networkService.submitTextInput(
                    sessionId: sessionId,
                    input: "skip",
                    audio: audio,
                    questionId: skippedQuestionId
                )
            }

            await handleQuizResponse(response, owner: attempt)
        } catch {
            guard attemptLedger.owns(attempt, "skip.error") else { return }
            await handleError(error, context: .submission, fallbackMessage: String(localized: "Failed to skip question", bundle: .interface, locale: .interface, comment: "Error prefix when skipping a question fails; error detail is appended"))

            Logger.quiz.error("❌ Error skipping question: \(error, privacy: .public)")
        }
    }

    /// End the current quiz session
    func endQuiz() async {
        guard let sessionId = currentSession?.id else { return }
        let abandoned = quizAbandonedEvent(reason: .endQuiz)

        quizTimersController.cancelAutoStopRecordingTimer()

        do {
            // #179: the X tap is user-initiated like any submit — bound it, or a
            // wedged end-session leaves the quiz screen up with nothing happening.
            try await withUserFacingTimeout(seconds: submitTimeoutSeconds, clock: clock) {
                try await self.networkService.endSession(sessionId: sessionId)
            }
            persistenceStore.clearSession()
            await audioDeviceState.stopAnyPlayingAudio() // Await properly (we're async here)
            trackAnalytics(abandoned)
            resetState()

            Logger.quiz.info("🎮 Quiz ended")
        } catch NetworkError.sessionNotFound {
            // Backend 404: the session is already gone (TTL expiry, backend restart, or a
            // prior end). This is *correct* backend behaviour — there is nothing left to clean
            // up server-side. The end-quiz invariant is "tapping X always returns Home", so
            // treat an already-ended session as success rather than stranding the user behind
            // a misleading "session not found" banner.
            Logger.quiz.info("🎮 Session already ended on backend (404) — resetting to home")
            trackAnalytics(abandoned)
            resetToHome()
        } catch {
            // Errors here mean the session may still be live on the backend (e.g. a timeout).
            // Surface a banner so the user knows server-side cleanup may not have happened and
            // can retry; do not silently drop a possibly-live session.
            errorMessage = String(localized: "Failed to end quiz: \(error.localizedDescription)", bundle: .interface, locale: .interface, comment: "Inline error when ending the quiz fails; placeholder is the underlying error")

            Logger.quiz.error("❌ Error ending quiz: \(error, privacy: .public)")
        }
    }

    /// End the quiz early but land on the results screen instead of Home
    /// (founder 2026-08-03): an early exit is "end the session now", scored on
    /// the questions answered so far — not a forfeit. Keeps `currentSession`
    /// (CompletionView/SetRecapView read their tallies from it); the backend
    /// end is best-effort, since locally the quiz is over either way and the
    /// server session TTLs out on its own.
    func endQuizWithResults() async {
        guard let sessionId = currentSession?.id else { return }
        let abandoned = quizAbandonedEvent(reason: .endWithResults)
        guard transition(to: .finished) else { return }
        endedEarlySessionId = sessionId
        trackAnalytics(abandoned)

        // Tear down everything answer-related (we may arrive mid-recording),
        // but leave the session tallies alone — the results screen reads them.
        taskBag.cancelAll()
        voiceCommandCoordinator.clearCommandHeard() // its hold went with the bag
        audioDeviceState.stopSilenceDetectionListening()
        quizTimersController.reset()
        isAutoRecording = false
        mcqVoiceMatchedKey = nil
        errorMessage = nil
        await audioDeviceState.stopAnyPlayingAudio()
        audioService.deactivateSession()
        persistenceStore.clearSession()
        voiceExperiment.endRound() // #204.9

        do {
            try await networkService.endSession(sessionId: sessionId)
        } catch {
            Logger.quiz.warning("⚠️ Backend end-session failed after early exit (session will TTL out): \(error, privacy: .public)")
        }

        Logger.quiz.info("🎮 Quiz ended early with results — score: \(self.score, privacy: .public)")
    }

    /// Resume a saved session
    func resumeSession() async {
        guard persistenceStore.currentSessionId != nil else {
            errorMessage = String(localized: "No saved session found", bundle: .interface, locale: .interface, comment: "Inline error: no previously saved quiz session exists to resume")
            return
        }

        // For now, just start a new quiz
        // In a full implementation, we'd fetch the session state from backend
        await startNewQuiz()
    }

    /// Reset to home screen immediately (without network call)
    func resetToHome() {
        // #240.9: Go Home from a round's error screen leaves the round too.
        if case .error = quizState, currentSession != nil {
            trackAnalytics(quizAbandonedEvent(reason: .errorScreen))
        }
        persistenceStore.clearSession()
        resetState()
        // Fire-and-forget is acceptable here: UI transition is immediate,
        // brief audio overlap is non-critical. Task is tracked via audioService state.
        Task {
            await audioService.stopPlayback()
        }

        Logger.quiz.info("🏠 Reset to home")
    }

    /// Pause auto-advance for current question only (not permanent)
    func pauseQuiz() {
        taskBag.cancel(.autoAdvance)
        isPaused = true

        Logger.quiz.info("⏸️ Current question paused - auto-advance will resume on next question")
    }

    /// TF build 90 (C1): the result's "Show question" sheet. Reading the
    /// question holds the auto-advance; the player goes on with Next or the
    /// toolbar's resume.
    func openResultQuestion() {
        if let question = resultQuestion ?? currentQuestion, let evaluation = resultEvaluation {
            trackAnalytics(.resultQuestionOpened(
                kind: question.sortedAnswerOptions.isEmpty ? .open : .mcq,
                verdict: evaluation.wasSkipped ? .skipped : evaluation.isCorrect ? .correct : .incorrect
            ))
        }
        holdResultAutoAdvance()
    }

    /// The result waits while the player reads the question or listens to the
    /// explanation, as on any touch on the result (`ResultView`'s tap
    /// gesture). Held here, not only by that gesture: an activation that is
    /// no touch (VoiceOver) let the 3 s countdown after the spoken verdict
    /// leave mid-explanation.
    func holdResultAutoAdvance() {
        guard quizState.isShowingResult, !isPaused,
              autoAdvanceCountdown > 0 || isAwaitingSpokenVerdict else { return }
        pauseQuiz()
    }

    /// Resume the auto-advance countdown for the *current* result without jumping to the
    /// next question. Distinct from `continueToNext()` (which advances immediately): the
    /// "Resume auto-advance" button must re-arm the countdown so the user stays on the
    /// result screen and the next question is reached via the timer, not instantly (#59.8).
    /// Clears the pause flag first — `startAutoAdvanceCountdown` bails while paused.
    func resumeAutoAdvance() {
        isPaused = false

        Task {
            // #243.8: the pace of a result the player held; a result that
            // waits for "next" gets its command window back instead of a
            // countdown. #260: the speech is over or stopped by the hold, so
            // it is the reading pause, never an advance at the very moment
            // the player resumed.
            guard let pace = resultPaceSeconds(afterSpokenVerdict: false) else {
                await armResultNextCommand()
                return
            }
            await quizTimersController.startAutoAdvanceCountdown(duration: pace, audioDuration: 0)
        }

        Logger.quiz.info("▶️ Resuming auto-advance countdown (staying on result)")
    }

    /// The result screen's Next button (recorded like every tap, #186 step 2).
    func continueToNext() {
        attemptLedger.record(.tap, "next")
        advanceFromResult()
    }

    /// Continue to next question after user paused current one — the Next
    /// button and the spoken "next"/"ok" alike.
    func advanceFromResult() {
        // Reset per-question pause state
        isPaused = false

        Task {
            await proceedToNextQuestion()
        }

        Logger.quiz.info("▶️ Continuing to next question - auto-advance re-enabled")
    }

    /// Resume the quiz (proceeds to next question immediately, no auto-advance)
    func resumeQuiz() {
        Task {
            await proceedToNextQuestion()
        }

        Logger.quiz.info("▶️ Quiz resumed - proceeding to next question")
    }

    /// Show the language picker sheet
    func showLanguagePicker() {
        showingLanguagePicker = true
    }

    /// Confirm language selection and start quiz
    func confirmLanguageAndStartQuiz() {
        showingLanguagePicker = false
        // Note: selectedLanguage is a computed property from settings
        // If using language picker, it should update settings.language directly
        Task {
            await startNewQuiz()
        }
    }

    // MARK: - Auto-Record

    /// Arm the think window that auto-starts the recording — auto-record is
    /// always on (#200, founder 2026-10-12). A re-record opens the mic on its
    /// own. `heldSeconds` continues a window a pause held; 0 = the full window.
    /// (Internal so the MCQ guard-removal regression can drive it directly — 45.3.)
    /// `afterSilentRead` (#208): nothing read the question aloud, so the window
    /// waits a silent reading pause first (`silentReadingPause`).
    func startRecordingOrTimer(resumingAt heldSeconds: Int = 0, afterSilentRead: Bool = false) {
        guard quizState == .askingQuestion, !isRerecording else { return }
        // Silent mode (founder 2026-11-22): no mic; the question waits for a
        // typed or tapped answer or Skip. #253.1: a quick game gives it a
        // deadline. Before the voice allowance, which has nothing to say in a
        // silent quiz.
        guard !isSilentMode else {
            startQuickSilentDeadline(resumingAt: heldSeconds)
            return
        }
        // Free tier split (2026-11-21): no think window and no mic when the
        // voice answers are used up; the question waits for a typed or tapped
        // answer.
        // #256: or the player chose to finish this quiz without voice.
        guard !isMicClosedForAnswers else {
            noteVoiceAllowanceSpent(nil)
            return
        }
        // #256: Plus is about to spend Voice pack credits; ask first.
        guard !presentPlusVoiceWarningIfDue() else { return }
        attemptLedger.latency.openWindow(questionId: currentQuestion?.id)
        quizTimersController.startThinkingTimeCountdown(
            resumingAt: heldSeconds,
            readingPause: afterSilentRead ? silentReadingPause : .zero
        )
    }

    /// #208 (founder 2026-10-16): with read-aloud muted, or a question without
    /// audio, the driver reads the question off the screen, so the countdown
    /// gives them that time before it starts draining.
    var silentReadingPause: Duration {
        QuizTimersController.silentReadingPause(for: currentQuestion?.question ?? "")
    }

    /// `owner` (#186 step 1) is the attempt that submitted the answer; `nil`
    /// means the caller holds the current attempt synchronously (tests).
    func handleQuizResponse(_ response: QuizResponse, owner: AttemptID? = nil) async { // internal for tests; RecordingCoordinator reaches it via an injected closure
        // #186: identity before phase — `.processing` is true for EVERY
        // question, so the state check below cannot tell a late response for
        // question N from the one question N+1 is waiting for.
        if let owner {
            guard attemptLedger.owns(owner, "quizResponse") else { return }
        }
        attemptLedger.record(.network, "quizResponse", response.evaluation?.result.rawValue)
        // Only the state that submitted may commit the answer. Everything below is
        // durable, user-visible state — the session score, the saved stats, the
        // per-session tallies, the recap row — while `.showingResult` is a legal
        // successor of .processing/.skipping ONLY. A response landing after its
        // submission was superseded (a spoken "stop" during an MCQ evaluation
        // returns to .askingQuestion but cannot cancel the inline request) used to
        // apply every side effect and then have its transition rejected: inflated
        // score, phantom recap row, and the driver stranded on a question the
        // backend had already moved past, with every later answer misgraded.
        guard quizState == .processing || quizState == .skipping else {
            let state = quizState.label
            Logger.quiz.error("❌ Dropping quiz response — state \(state, privacy: .public) did not submit it")
            return
        }

        // Guard against concurrent calls (safe: @MainActor serializes access)
        guard !isProcessingResponse else {
            Logger.quiz.warning("⚠️ handleQuizResponse already in progress, ignoring duplicate call")
            return
        }
        isProcessingResponse = true
        defer { isProcessingResponse = false }

        // Cancel any previous auto-advance task
        taskBag.cancel(.autoAdvance)

        // Update session state
        currentSession = response.session

        // CRITICAL: Validate evaluation exists before showing result
        guard var evaluation = response.evaluation else {
            Logger.quiz.error("❌ No evaluation in response, cannot show result")
            setError(
                message: String(localized: "Could not evaluate your answer. Please try again.", bundle: .interface, locale: .interface, comment: "Shown when the server response contained no evaluation"),
                context: .submission
            )
            return
        }

        // Validate question ID matches between evaluation and current question
        if let evalQuestionId = evaluation.questionId,
           let currentQId = currentQuestion?.id,
           evalQuestionId != currentQId
        {
            Logger.quiz.warning("⚠️ MISMATCH: evaluation.questionId=\(evalQuestionId, privacy: .public) != currentQuestion.id=\(currentQId, privacy: .public)")
        }

        // CRITICAL: Capture the current question for the result state
        // The associated value bundles question + evaluation together,
        // making it impossible to show stale/mismatched data
        guard let question = currentQuestion else {
            setError(message: String(localized: "No question to evaluate", bundle: .interface, locale: .interface, comment: "Inline error: result arrived but there is no current question to pair it with"), context: .general)
            return
        }

        // #253.1: a quick game's deadline went out as a skip; it counts as wrong.
        let timedOut = takeQuickTimeout(question: question, evaluation: evaluation)
        if timedOut { evaluation = evaluation.timedOut }

        // #205: the crowd strip belongs to this question's result card.
        if let crowd = response.crowd {
            activeDaily?.crowds[question.id] = crowd
        }

        // Update quiz stats (streak tracking)
        if evaluation.result != .skipped {
            streakBeforeLastAnswer = quizStats.currentStreak
            quizStats.recordAnswer(isCorrect: evaluation.isCorrect)
            persistenceStore.saveStats(quizStats)
        }

        // Per-session tallies for the completion breakdown (54.13)
        if evaluation.result == .correct {
            sessionCorrectCount += 1
        } else if evaluation.result == .incorrect {
            sessionIncorrectCount += 1
        }

        // Store NEXT question separately (don't update currentQuestion yet!)
        // This prevents the next question from flashing before showing results
        nextQuestion = response.currentQuestion
        nextQuestionAudioUrl = response.audio?.questionUrl
        // #182: no next question AND not finished = the pack is still being
        // generated. The advance path reads this to wait instead of ending.
        awaitingNextQuestion = response.awaitingQuestion

        // A pack question waits until it is on screen (#200).
        recordServedLibraryQuestion(response.currentQuestion)

        // #132 Track E: freeze this result for the end-of-set recap — in BOTH
        // reveal modes, so flipping the setting mid-set still yields a full list.
        recapEntries.append(RecapEntry(
            number: recapEntries.count + 1,
            question: question,
            evaluation: evaluation
        ))

        // Auto-extend session TTL to prevent timeout on long drives
        if let sessionId = currentSession?.id {
            Task {
                do {
                    try await networkService.extendSession(sessionId: sessionId, minutes: 30)
                } catch {
                    // Fire-and-forget by design, but warn-log so silent TTL drift (a 404 on a
                    // later endQuiz / extend) is diagnosable rather than invisible (#59.4).
                    Logger.quiz.warning("⚠️ Failed to extend session TTL: \(error, privacy: .public)")
                }
            }
        }

        // #132 Track E (founder pick 2026-07-29): deferred reveal = NO
        // interstitial at all. The verdict is neither shown nor spoken —
        // feedback TTS would be an audible interstitial that gives the verdict
        // away — and the next question appears immediately (or the recap, after
        // the last one). Untracked Task, mirroring how proceedToNextQuestion
        // runs outside this method in the per-question flow: holding
        // isProcessingResponse through the next question's TTS would drop a
        // fast tap-answer on that question.
        let resultOwner = currentAttempt
        // #260 (founder 2026-12-13): an explicit skip has no interstitial in
        // any mode: the same immediate advance, plus (quick game only, #224.8)
        // a brief note of the right answer. A timed-out question was turned
        // into a wrong answer above, so it shows its result like any answer.
        // The daily challenge is no exception (founder 2026-12-13): its skip
        // goes straight on too; the crowd strip stays on answered questions.
        let explicitSkip = evaluation.result == .skipped
        if answerRevealMode == .endOfSet || explicitSkip {
            if unplayableQuestionId == question.id {
                showSoundReplacedNote()
            } else if explicitSkip, isQuickGame {
                showQuickSkipNote(evaluation.correctAnswer)
            }
            taskBag.add(Task { [weak self] in
                guard let self, self.attemptLedger.ownsQuestion(resultOwner, "deferredAdvance") else { return }
                await self.advanceToNextQuestionOrFinish()
            }, key: .deferredAdvance)
            return
        }

        // IMPORTANT: Show result screen BEFORE playing audio
        // This ensures ResultView is visible when audio starts playing
        transition(to: .showingResult(question: question, evaluation: evaluation))
        // #224: the result screen has no command window (buttons + auto-advance
        // only; #243.8: "next" once a result that waits has spoken its
        // verdict); this refresh tears the previous question's listener down.
        refreshCommandWindow()

        // #240.9: the countdown follows the spoken verdict (a short pause
        // after it ends) instead of running 8 s over it. 59.7 Bug B (the bar
        // invisible while the verdict played) stays fixed: the result shows
        // the countdown held full until the verdict ends. The wait runs under
        // `.autoAdvance`, so a pause or leaving the result ends it (the
        // verdict itself plays on); the countdown then takes the key over.
        taskBag.add(Task {
            // #186: a result already left behind (Next tapped before this ran)
            // must not start talking or counting over the next question.
            guard attemptLedger.ownsQuestion(resultOwner, "resultFeedback.start") else { return }
            // #250: and the explanation after it, unless Quick quiz or read-aloud off.
            let countdown = await speakResultThenPace(
                response.audio,
                explanation: question.explanation ?? evaluation.explanation
            )
            guard !Task.isCancelled,
                  attemptLedger.ownsQuestion(resultOwner, "resultFeedback.countdown") else { return }
            guard let countdown else {
                await armResultNextCommand()
                return
            }
            await quizTimersController.startAutoAdvanceCountdown(duration: countdown, audioDuration: 0)
        }, key: .autoAdvance)
    }

    /// Proceed to next question or finish quiz — the per-question flow's
    /// advance (Next button, auto-advance timer, voice "next").
    func proceedToNextQuestion() async {
        // Only proceed if currently showing results
        guard quizState.isShowingResult else {
            Logger.quiz.warning("⚠️ Ignoring proceedToNextQuestion - not in showingResult state")
            return
        }
        await advanceToNextQuestionOrFinish()
    }

    /// The shared advance body: from the result screen (per-question flow) or
    /// straight from `.processing`/`.skipping` (#132 E deferred flow — the
    /// caller has already decided no result screen will be shown).
    private func advanceToNextQuestionOrFinish() async {
        // Guard against concurrent calls (safe: @MainActor serializes access).
        // Checked-and-set before any `await` so a second concurrent call
        // (double-tap Next, or Next racing auto-advance) is a silent no-op
        // instead of clobbering state the first call already advanced (#100).
        guard !isAdvancing else {
            Logger.quiz.warning("⚠️ advance already in progress, ignoring duplicate call")
            return
        }
        isAdvancing = true
        defer { isAdvancing = false }

        // Cancel any pending auto-advance
        taskBag.cancel(.autoAdvance)

        // Reset per-question pause and re-record state when moving to next question
        isPaused = false
        isRerecording = false

        // CRITICAL: Stop any playing feedback audio before transitioning
        // This ensures clean state transition from ResultView to QuestionView
        await audioDeviceState.stopAnyPlayingAudio()

        // Small delay to ensure audio cleanup completes (real time on purpose —
        // a hardware settle is not a quiz timer, #180 track A)
        try? await settleClock.sleep(for: .milliseconds(100))

        // Determine next state based on session status
        if let session = currentSession, session.isFinished {
            finishQuiz()
        } else if nextQuestion == nil, awaitingNextQuestion {
            // #182: the player caught up with the generator. The set is NOT over —
            // park on the waiting panel and poll until the question lands.
            enterAwaitingQuestion()
        } else {
            // More questions remain - NOW update currentQuestion with stored next question
            // This ensures the next question only appears AFTER showing results
            currentQuestion = nextQuestion
            nextQuestion = nil // Clear after use
            markPackQuestionShown(currentQuestion)

            // Transition to asking question state
            transition(to: .askingQuestion)

            // Play next question audio if available
            if let questionUrl = nextQuestionAudioUrl {
                await audioDeviceState.playQuestionAudio(from: questionUrl)
                nextQuestionAudioUrl = nil // Clear after use
            } else {
                // No audio — a silent reading pause (#208), the think window, then auto-record
                startRecordingOrTimer(afterSilentRead: true)
            }

            let nextQuestionText = currentQuestion?.question ?? "unknown"
            Logger.quiz.info("❓ Showing next question: \(nextQuestionText, privacy: .public)")
        }
    }

    /// End of the set: stats, teardown, result screen. Shared by the normal
    /// advance and the #182 poll, which can also discover the pack has closed.
    private func finishQuiz() {
        quizStats.recordQuizCompleted()
        persistenceStore.saveStats(quizStats)
        transition(to: .finished)
        persistenceStore.clearSession()
        voiceExperiment.endRound() // #204.9: the next round assigns afresh
        // #189 M4: the result screen's command listener was still live — the
        // mic stayed hot on the results and the recap played over a running
        // engine. Down before the session goes, like `endQuizWithResults`.
        audioDeviceState.stopSilenceDetectionListening()
        // #243 decision 5 (founder 2026-11-24): every round end (score, recap,
        // daily challenge) says the score and offers "ďalší" / "domov" (#248) and
        // listens for those words. It releases the session once it has spoken.
        let quotaLimit = roundEndQuotaLimit
        roundEndQuotaLimit = nil
        if endsOnRecap, recapReadsItself {
            // The recap reads its summary first (SetRecapView starts it); the
            // line follows the read (`resumeRoundEndAfterRecapRead`). Release
            // the audio session so Spotify/podcasts resume full volume.
            audioService.deactivateSession()
            if let quotaLimit { scheduleRoundEndPaywall(quotaLimit) }
        } else {
            announceSetFinished(thenPaywall: quotaLimit)
        }

        let finalScore = score
        Logger.quiz.info("🎮 Quiz finished! Final score: \(finalScore, privacy: .public)")
    }

    /// Whether `.finished` shows the end-of-set recap (which narrates itself)
    /// rather than the score screen — the same test ContentView routes on.
    var endsOnRecap: Bool {
        answerRevealMode == .endOfSet && !recapEntries.isEmpty
    }

    /// The reveal this round uses: the setting, except that the daily
    /// challenge (#205) always reveals per question — its crowd strip lives on
    /// the result card.
    var answerRevealMode: AnswerRevealMode {
        activeDaily == nil ? settings.answerRevealMode : .perQuestion
    }

    /// #189: a submit, skip or re-answer came back `session_finished` — the set
    /// is over server-side, so land on the results exactly like the normal end
    /// of the set. Asking again (the old voice path) looped the driver on a
    /// question the server no longer has open.
    private func finishSetEndedByServer() {
        attemptLedger.record(.network, "sessionFinished", quizState.label)
        guard quizState.validTransitions.contains(QuizState.finished.label) else { return }
        finishQuiz()
    }

    // MARK: - #182 Awaiting the next pack question

    /// Park the quiz on the waiting panel and start the poll. Everything that
    /// captures or counts down is taken down first: there is no question on
    /// screen, so a live mic or a running answer timer would be answering thin
    /// air (and, in a car, listening to the conversation).
    private func enterAwaitingQuestion() {
        currentQuestion = nil
        nextQuestionAudioUrl = nil
        quizTimersController.cancelThinkingTime()
        quizTimersController.cancelAutoStopRecordingTimer()
        recordingCoordinator.cancelSilenceDetection()
        audioDeviceState.stopSilenceDetectionListening()
        isAutoRecording = false

        guard transition(to: .awaitingQuestion) else { return }
        startAwaitingQuestionPoll()
    }

    /// Poll `next-question` until the question lands, the pack closes, or the
    /// network gives up. Held in the taskBag so quit/reset/new-quiz
    /// (`cancelAll`) kill it — a poll that outlived its quiz would drag a dead
    /// session's question onto the next one.
    private func startAwaitingQuestionPoll() {
        guard let sessionId = currentSession?.id else { return }
        taskBag.add(Task { [weak self] in
            await self?.pollForNextQuestion(sessionId: sessionId)
        }, key: .awaitingQuestion)
    }

    private func pollForNextQuestion(sessionId: String) async {
        var consecutiveErrors = 0
        let audio = requestsSpokenAudio

        while !Task.isCancelled {
            // The state is the poll's licence to run: a quit, a reset or an
            // early "see results" moves it, and the poll must not write into
            // the screen that replaced it.
            guard quizState == .awaitingQuestion else { return }

            do {
                let response = try await networkService.nextQuestion(sessionId: sessionId, audio: audio)
                consecutiveErrors = 0
                if Task.isCancelled { return }
                guard quizState == .awaitingQuestion else { return }
                if await handleNextQuestionResponse(response) { return }
            } catch {
                if Task.isCancelled { return }
                consecutiveErrors += 1
                Logger.network.warning("⚠️ next-question poll failed (\(consecutiveErrors, privacy: .public)): \(error, privacy: .public)")
                if consecutiveErrors > Self.maxAwaitingQuestionPollErrors {
                    guard quizState == .awaitingQuestion else { return }
                    await handleError(
                        error,
                        context: .submission,
                        fallbackMessage: String(localized: "Couldn't load the next question", bundle: .interface, locale: .interface, comment: "Error prefix when polling for the next question of a still-generating pack keeps failing; error detail is appended")
                    )
                    return
                }
            }

            do {
                try await clock.sleep(for: .seconds(awaitingQuestionPollIntervalSeconds))
            } catch {
                return // cancelled
            }
        }
    }

    /// Apply one `next-question` answer. Returns true when the wait is over
    /// (a question arrived, or the pack closed), false to keep polling.
    ///
    /// Deliberately NOT routed through `handleQuizResponse`: that path requires
    /// an `evaluation` (nothing was answered here) and would reject the state.
    @discardableResult
    func handleNextQuestionResponse(_ response: QuizResponse) async -> Bool { // internal for tests
        guard quizState == .awaitingQuestion else { return true }
        currentSession = response.session
        awaitingNextQuestion = response.awaitingQuestion

        if let question = response.currentQuestion {
            currentQuestion = question
            nextQuestion = nil
            recordServedLibraryQuestion(question)
            markPackQuestionShown(question)
            guard transition(to: .askingQuestion) else { return true }
            Logger.quiz.info("❓ Pack question arrived after wait: \(question.id, privacy: .public)")
            // Same path a served question normally takes: TTS if we have it,
            // otherwise straight to the think window.
            if let questionUrl = response.audio?.questionUrl {
                await audioDeviceState.playQuestionAudio(from: questionUrl)
            } else {
                startRecordingOrTimer(afterSilentRead: true)
            }
            return true
        }

        if response.session.isFinished {
            // The pack closed with nothing left — this is the honest end of the
            // set, not a failure.
            finishQuiz()
            return true
        }

        return false
    }

    /// Repeat the current question audio (public for UI button)
    func repeatQuestion() async {
        // #243.4 (B2): from the no-answer sheet, back to the question: read it
        // again, then a fresh think window, as after any read.
        if quizState == .processing {
            guard await recordingCoordinator.leaveNoAnswerSheetForQuestion() else { return }
            if recordingCoordinator.currentQuestionAudioUrl == nil {
                refreshCommandWindow()
                startRecordingOrTimer(afterSilentRead: true)
                return
            }
        }
        if quizState == .askingQuestion, let audioUrl = recordingCoordinator.currentQuestionAudioUrl {
            quizTimersController.cancelThinkingTime()
            await audioDeviceState.stopAnyPlayingAudio()
            await audioDeviceState.playQuestionAudio(from: audioUrl)
        }
    }

    private func resetState() {
        // Cancel every long-lived background task in one call.
        taskBag.cancelAll()

        // Stop silence detection / barge-in listening
        audioDeviceState.stopSilenceDetectionListening()

        // #204.9: the quiz round is over; the manual switches apply until the
        // next one (resumeSession starts a new round via startNewQuiz).
        voiceExperiment.endRound()

        // Reset all state
        // Note: audio stop must be awaited by async callers (endQuiz) before resetState().
        // resetToHome() fires an untracked Task separately — brief audio overlap is acceptable.
        isProcessingResponse = false
        isAdvancing = false
        transition(to: .idle)
        // Release audio session so Spotify/podcasts resume full volume after
        // the quiz is torn down (resetToHome / endQuiz / paywall reset).
        audioService.deactivateSession()
        quickSkipNote = nil
        showsSoundReplacedNote = false
        quickTimeoutQuestionId = nil
        typedAnswerDraft = nil
        currentQuestion = nil
        currentSession = nil // also zeroes the derived score/questionsAnswered (T7)
        sessionCorrectCount = 0
        sessionIncorrectCount = 0
        recapEntries = []
        clearAcceptedAnswers()
        activeDaily = nil
        activeShare = nil
        activeFamily = nil
        errorMessage = nil
        nextQuestionAudioUrl = nil
        nextQuestion = nil
        awaitingNextQuestion = false
        isRerecording = false
        isAutoRecording = false
        // The two ownerless façade fields (T7) — no child owns them, so this is
        // their single explicit reset site.
        activeErrorModel = nil
        mcqVoiceMatchedKey = nil
        // T7 unified reset model: full teardown clears every child's scoped
        // state through one reset() per child instead of scattered per-field
        // writes (paywall/mic-picker sheets + command capture + timers +
        // recording/confirmation clusters).
        entitlementReconciler.reset()
        audioDeviceState.reset()
        voiceCommandCoordinator.reset()
        quizTimersController.reset()
        recordingCoordinator.reset()
    }

    // MARK: - Question History Management

    /// Number of questions in history
    var questionHistoryCount: Int {
        persistenceStore.askedQuestionIds.count
    }

    /// Reset question history (allows previously seen questions to appear again)
    func resetQuestionHistory() {
        persistenceStore.clearHistory()

        Logger.persistence.info("🗑️ Question history reset by user")
    }
}

// MARK: - Preview Helpers

#if DEBUG
    extension QuizViewModel {
        static let preview: QuizViewModel = {
            let viewModel = QuizViewModel(
                networkService: MockNetworkService(),
                audioService: MockAudioService(),
                persistenceStore: MockPersistenceStore()
            )
            viewModel.currentQuestion = Question.preview
            viewModel.quizState = .askingQuestion
            viewModel.settings.audioMode = AudioMode.default.id
            return viewModel
        }()

        static let previewWithEvaluation: QuizViewModel = {
            let viewModel = QuizViewModel(
                networkService: MockNetworkService(),
                audioService: MockAudioService(),
                persistenceStore: MockPersistenceStore()
            )
            viewModel.currentQuestion = Question.preview
            viewModel.currentSession = QuizSession.preview(score: 1.0, answered: 1)
            viewModel.quizState = .showingResult(
                question: Question.preview,
                evaluation: Evaluation.previewCorrect
            )
            viewModel.settings.audioMode = AudioMode.default.id
            return viewModel
        }()
    }
#endif
