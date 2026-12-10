//
//  QuizViewModel+QuickGame.swift
//  Hangs
//
//  #224.8 — "Quick quiz" (canvas D2 + D4). With the setting on, a skipped
//  question lands straight on the next one: no result screen, no explanation,
//  just a short note of the right answer. The skip request itself is the
//  unchanged one (quota, stats and the recap row are written in
//  `handleQuizResponse`); only what the player sees after it differs, and the
//  state moves through the same `.skipping` → `.askingQuestion` transition the
//  deferred-reveal flow already uses. Answered questions still show results.
//
//  #253.1 (founder 2026-11-29/30): the quick game has a hard deadline and no
//  pause. By voice, the think window and the answer window are the time: an
//  answer window that ends without an answer times the question out, with no
//  "Think more." and no Again / Skip sheet. In a silent quiz the question has
//  5 s (multiple choice) or 15 s (typed) from its first frame; a typed answer
//  that is not sent yet goes out when the time runs out. A question whose
//  time ran out is the same skip request, counted as a wrong answer, with the
//  right answer in the note.
//

import Foundation

extension QuizViewModel {
    /// How long the "Skipped, correct: X" note stays on the next question.
    static let quickSkipNoteDuration: Duration = .seconds(4)

    /// #253.1: a silent quick game's time for a multiple-choice question.
    static let quickChoiceDeadline = 5
    /// #253.1: a silent quick game's time for a typed answer.
    static let quickTypedDeadline = 15

    /// The quick game is on for this round. A family round (#236) plays it
    /// too since founder 2026-12-02, with more time (`quickTimeScale`). The
    /// daily challenge follows the player's pace (founder 2026-12-01): its
    /// skips lose the result card and crowd strip, its round end stays whole.
    var isQuickGame: Bool {
        settings.quickGame
    }

    /// #253 (founder 2026-12-02): how many times the adult quick-game limits
    /// a round with kids gets, the younger the more. The one place to change
    /// them; nil = no kids, the adult limits.
    static func quickTimeScale(for band: FamilyBand?) -> Double {
        switch band {
        case nil: 1
        case .kids10to12: 1.5
        case .kids7to9: 2
        case .kids4to6: 3
        }
    }

    /// The band of the family round in play.
    var sessionFamilyBand: FamilyBand? {
        currentSession?.ageBand.flatMap(FamilyBand.init(rawValue:))
    }

    /// An adult quick-game limit for this round, scaled up for kids and
    /// rounded up to a whole second (5 s × 1.5 = 8 s). Outside the quick
    /// game, and for "no limit" (-1) or 0, it is the value as given.
    func quickSeconds(_ adultSeconds: Int) -> Int {
        guard isQuickGame, adultSeconds > 0 else { return adultSeconds }
        return Int((Double(adultSeconds) * Self.quickTimeScale(for: sessionFamilyBand)).rounded(.up))
    }

    /// The voice think window: the player's preset, scaled in a quick game with kids.
    var thinkWindowSeconds: Int {
        quickSeconds(isQuickGame ? timedThinkingSeconds : settings.thinkingTime)
    }

    /// The voice "time to start speaking" window and the hidden dead-air
    /// cap, scaled the same way.
    func quickVoiceWindow(_ adultSeconds: TimeInterval) -> TimeInterval {
        guard isQuickGame else { return adultSeconds }
        return adultSeconds * Self.quickTimeScale(for: sessionFamilyBand)
    }

    /// Whether this evaluation is a skip the quick quiz answers with the note.
    func quickGameSkips(_ evaluation: Evaluation) -> Bool {
        isQuickGame && evaluation.result == .skipped
    }

    /// #252 (founder 2026-11-27): "Quick game" shows only whether the answer
    /// was right; "With explanations" adds the explanation and its source.
    var resultShowsExplanation: Bool {
        !isQuickGame
    }

    func showQuickSkipNote(_ correctAnswer: String, timedOut: Bool = false) {
        let answer = correctAnswer.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !answer.isEmpty else { return }
        quickSkipNote = answer
        quickNoteTimedOut = timedOut
        taskBag.add(Task { [weak self] in
            guard let self else { return }
            try? await clock.sleep(for: Self.quickSkipNoteDuration)
            guard !Task.isCancelled else { return }
            quickSkipNote = nil
        }, key: .quickSkipNote)
    }

    /// A tap or swipe on the note: gone now, and its pending auto-clear is
    /// cancelled so it cannot clear a newer note.
    func dismissQuickNote() {
        guard quickSkipNote != nil else { return }
        taskBag.cancel(.quickSkipNote)
        quickSkipNote = nil
    }

    /// The Home "Game mode" menu.
    func setQuickGame(_ on: Bool) {
        guard settings.quickGame != on else { return }
        settings.quickGame = on
        trackAnalytics(.quickGameChanged(enabled: on))
    }

    // MARK: - The deadline (#253.1)

    /// A silent quiz's question window: only the quick game has one.
    func startQuickSilentDeadline(resumingAt heldSeconds: Int = 0) {
        guard isQuickGame, let question = currentQuestion else { return }
        let seconds = quickSeconds(question.isMultipleChoice ? Self.quickChoiceDeadline : Self.quickTypedDeadline)
        quizTimersController.startThinkingTimeCountdown(resumingAt: heldSeconds, quickDeadline: seconds)
    }

    /// The question screen's typed field changed.
    func noteTypedDraft(_ text: String) {
        guard let id = currentQuestion?.id else { return }
        typedAnswerDraft = (id, text)
    }

    /// The window ran out in a quick game. Handed to a task of its own: the
    /// skip cancels the window whose task calls this.
    func quickDeadlinePassed() {
        guard isQuickGame, quizState == .askingQuestion, let question = currentQuestion else { return }
        let owner = currentAttempt
        let draft = typedAnswerDraft?.questionId == question.id
            ? typedAnswerDraft?.text.trimmingCharacters(in: .whitespacesAndNewlines) ?? "" : ""
        taskBag.add(Task { [weak self] in
            guard let self, attemptLedger.ownsQuestion(owner, "quickDeadline.handoff") else { return }
            if !draft.isEmpty, !question.isMultipleChoice {
                trackAnalytics(quickTimedOutEvent(draftSent: true))
                await resubmitAnswer(String(draft.prefix(TextInputLimit.answer)))
            } else {
                await submitSkip(timedOut: true)
            }
        }, key: .quickDeadline)
    }

    /// Whether this response is the deadline's skip. One-shot.
    func takeQuickTimeout(question: Question, evaluation: Evaluation) -> Bool {
        defer { quickTimeoutQuestionId = nil }
        return quickTimeoutQuestionId == question.id && evaluation.result == .skipped
    }

    func quickTimedOutEvent(draftSent: Bool) -> AnalyticsEvent {
        .quickAnswerTimedOut(
            mode: isSilentMode ? .silent : .voice,
            kind: currentQuestion?.isMultipleChoice == true ? .mcq : .open,
            draftSent: draftSent
        )
    }
}

extension Evaluation {
    /// #253.1: a quick game's skip after its time ran out, as a wrong answer.
    var timedOut: Evaluation {
        Evaluation(
            userAnswer: "",
            result: .incorrect,
            points: 0,
            correctAnswer: correctAnswer,
            questionId: questionId,
            explanation: explanation,
            headlineAnswer: headlineAnswer
        )
    }
}
