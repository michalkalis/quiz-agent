//
//  QuizViewModel+QuestionScreen.swift
//  Hangs
//
//  What the question screen derives from the quiz state: sheet presentation,
//  the busy predicate, the progress counter, the matched-option label and the
//  listen-bar phase. Moved out of QuestionView in #194 A1 so the redesign only
//  restyles layout and cannot change these rules.
//

import Foundation

extension QuizViewModel {
    /// The confirmation sheet is on screen. #173 C2: `confirmAnswer()` clears
    /// `showAnswerConfirmation` synchronously (its single-flight token), so the
    /// sheet's presentation outlives it by `isEvaluatingAnswer` — the driver keeps
    /// looking at the button they pressed while the answer is graded. One
    /// predicate for both the sheet and the #174 A1 dim, so the quiz can never be
    /// dimmed without the sheet or vice versa.
    var isAnswerSheetPresented: Bool {
        showAnswerConfirmation || isEvaluatingAnswer
    }

    /// The sheet shows its Transcribing spinner. `!isEditingTranscript`: deleting
    /// the whole prefill while editing must not flip the sheet into the spinner
    /// (TF build 53 "dialog vanished" bug). `!noAnswerCaptured` (#171 Track B):
    /// the no-answer sheet is also `.processing` with an empty field, but nothing
    /// is in flight — the spinner there would hide the Confirm CTA.
    var isAnswerSheetTranscribing: Bool {
        quizState == .processing && transcribedAnswer.isEmpty
            && !isEditingTranscript && !noAnswerCaptured
    }

    /// "Something is in flight and no sheet is covering the question screen."
    /// The confirmation sheet also lives in `.processing` (every voice answer
    /// passes through it, and since #173 C2 it stays up until the result lands),
    /// so the controls underneath must not read as busy while the driver is
    /// still being asked to confirm.
    var isQuestionScreenBusy: Bool {
        guard !showAnswerConfirmation, !isEvaluatingAnswer else { return false }
        return quizState == .processing || quizState == .skipping
    }

    var questionScreenTotal: Int {
        currentSession?.maxQuestions ?? settings.numberOfQuestions
    }

    /// 1-based, clamped to the set so the progress header never reads 0/10 or 11/10.
    var questionScreenNumber: Int {
        let total = questionScreenTotal
        let number = askedQuestionNumber ?? questionsAnswered + 1
        return min(max(number, 1), max(total, 1))
    }

    /// #171 Track I: "A · Kocka" for the confirmation sheet when a spoken answer
    /// resolved to an MCQ option. Derived from the same `mcqVoiceMatchedKey` the
    /// option grid highlights, so the sheet can never disagree with the grid.
    var matchedVoiceOptionLabel: String? {
        guard let key = mcqVoiceMatchedKey,
              let question = currentQuestion,
              let value = question.possibleAnswers?[key]
        else { return nil }
        return "\(question.optionLabel(for: key)) · \(value)"
    }

    /// TF build 90: the hint the open mic's bar carries. The retry line wins,
    /// as it did when both were lines of their own.
    var answerBarNote: ListenBar.AnswerNote? {
        if showsEmptyAnswerRetryHint { return .didNotCatch }
        return showsSpellingHint ? .spelling : nil
    }

    /// #257.2: what the button for `command` shows. Armed = the command listener
    /// is live and this phase routes the command (`QuestionListenPhase.commands`).
    func voiceButtonState(
        for command: VoiceCommand,
        phase: QuestionListenPhase?,
        isDisabled: Bool = false
    ) -> LivingVoiceButtonState {
        QuestionVoiceControls.buttonState(
            for: command,
            heard: commandHeard,
            isArmed: commandListenerHint != nil && (phase?.commands.contains(command) ?? false),
            isDisabled: isDisabled
        )
    }

    /// The round came from a friend's link (switch on): its round end offers
    /// "Send to a friend" where a played round offers "Next quiz".
    var isFriendsRound: Bool { activeShare != nil && sharedQuizEnabled() }

    /// #257 (founder 2026-12-10): is the button for `command` on `screen` right
    /// now? A spoken command is live only while its button is. The lexicon
    /// lists everything a screen can route; this names what the layout shows.
    func offersCommand(_ command: VoiceCommand, on screen: VoiceCommandScreen) -> Bool {
        switch (screen, command) {
        // Answer is on screen on open and multiple-choice questions alike
        // (founder 2026-12-11); a silent quiz has none, and on multiple choice
        // none while the mic is closed (the open question's Answer opens the
        // typed field then; the options are already tappable).
        case (.question, .answer):
            !isSilentMode && (currentQuestion?.isMultipleChoice != true || !isMicClosedForAnswers)
        // A friend's round end has "Send to a friend" instead of "Next quiz".
        case (.setEnd, .next): !isFriendsRound
        // "Try Again" exists only for an error that can be retried.
        case (.error, .again): activeErrorModel?.retryAction == .retryOperation
        default: true
        }
    }

    /// #257: the button for `command` on a round-end or error screen: lit while
    /// that screen listens for it, the mint flash when it fired, plain when
    /// commands are off or the layout has no such button.
    func endScreenButtonState(for command: VoiceCommand, on screen: VoiceCommandScreen) -> LivingVoiceButtonState {
        QuestionVoiceControls.buttonState(
            for: command,
            heard: commandHeard,
            isArmed: commandListenerHint != nil && offersCommand(command, on: screen)
        )
    }

    /// #257.2: the one line the screen keeps near its buttons now that the
    /// hint bar is gone (commands off, mic refused, spelling hint).
    ///
    /// #263 (founder 2026-12-14): a spoken command that matched nothing is NOT a
    /// line here any more. It flashed too briefly to read and moved the question
    /// card; the amber glow (`voiceFeedbackPhase == .unmatched`) still tells it.
    /// The confirmation sheet keeps its own note (`sheetVoiceNote`).
    func questionVoiceNote(phase: QuestionListenPhase?) -> QuestionVoiceNote? {
        QuestionVoiceNote.current(
            accessory: phase.flatMap { commandsAccessory(for: $0) },
            feedback: .idle,
            answerNote: answerBarNote,
            isRecording: quizState == .recording
        )
    }

    /// #179 D1: the one state model, asked the same way by both question types.
    func listenPhase(for question: Question) -> QuestionListenPhase? {
        QuestionListenPhase.current(
            quizState: quizState,
            answerWindowRemaining: answerWindowRemaining,
            answerWindowTotal: answerWindowTotal,
            answerKind: question.sortedAnswerOptions.count == 2
                ? .trueFalse
                : (question.usesLetterLabels ? .mcqLetters : .mcq),
            isReadingQuestion: isReadingQuestion
        )
    }

    /// #237 (canvas pick L1): the listen bar's trailing control in this phase
    /// — "Turn on", "Preparing commands…" or "Settings" — or `nil`.
    /// Silent mode offers none: nothing listens, not even with the mic denied.
    func commandsAccessory(for phase: QuestionListenPhase) -> ListenBar.CommandsAccessory? {
        guard !isSilentMode else { return nil }
        return voiceCommandCoordinator.commandsBarAccessory(
            phaseHasCommands: !phase.commands.isEmpty,
            micDenied: audioService.microphonePermissionStatus == .denied
        )
    }

    /// #237: the player turned commands on (onboarding or the listen bar).
    @discardableResult
    func enableVoiceCommands(source: VoiceCommandsSource) async -> Bool {
        await voiceCommandCoordinator.enableCommands(source: source)
    }

    /// #237: "Turn on" on the listen bar. The system prompt covers the
    /// question, so the quiz holds still under it — the read and the think
    /// window would otherwise run out, and the mic open, behind the alert —
    /// and continues where it stopped once the player answered.
    func turnOnVoiceCommandsFromListenBar() async {
        let holdsQuiz = !isPaused && canPauseQuiz
        if holdsQuiz { enterPause() }
        await enableVoiceCommands(source: .listenBar)
        if holdsQuiz { exitPause() }
    }

    /// #208: a question read is playing, or is about to (the first question's
    /// hardware settle). What the bar may call "Reading the question".
    var isReadingQuestion: Bool {
        isPlayingQuestionTTS || isQuestionReadPending
    }
}
