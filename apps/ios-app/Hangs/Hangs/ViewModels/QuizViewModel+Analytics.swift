//
//  QuizViewModel+Analytics.swift
//  Hangs
//
//  #51: the quiz's product analytics. Every event rides on an existing
//  transition; the session id is attached here so the app's events join the
//  server's own quiz events (`quiz_started`, `answer_evaluated`, …).
//

import Foundation

extension QuizViewModel {
    /// The child coordinators reach this through their injected closure.
    func trackAnalytics(_ event: AnalyticsEvent) {
        analytics.track(event, sessionId: currentSession?.id)
    }

    /// Right after a quiz starts: where it came from and where its sound goes.
    func trackQuizContext(entryPoint: QuizEntryPoint) {
        trackAnalytics(.quizContext(
            audioRoute: .current,
            voiceCommandsEnabled: settings.voiceCommandsEnabled,
            entryPoint: entryPoint,
            timezone: TimeZone.current.identifier,
            quickGame: isQuickGame,
            silentMode: isSilentMode
        ))
    }

    /// #240.9: leaving a round early — how, and on which question. Built
    /// before the exit tears the state down.
    func quizAbandonedEvent(reason: QuizLeaveReason) -> AnalyticsEvent {
        .quizAbandoned(
            questionsAnswered: questionsAnswered,
            phase: quizState.label,
            reason: reason,
            question: questionScreenNumber
        )
    }

    /// The paywall came on screen; the source is kept so a missing-products
    /// event from the same paywall can name it.
    func trackPaywallViewed(_ source: PaywallSource) {
        paywallSource = source
        trackAnalytics(.paywallViewed(source: source))
    }

    /// The open paywall has no products to sell (the store returned no offerings).
    func trackPaywallProductsMissing() {
        guard let paywallSource else { return }
        trackAnalytics(.paywallProductsMissing(source: paywallSource))
    }

    /// Settings screen closed: one `setting_changed` per audited setting that
    /// differs from `old` (the snapshot taken when it opened). Language is sent
    /// by `chooseLanguage`; values are bool, number or enum code only.
    func trackSettingsChanges(since old: QuizSettings) {
        let new = settings
        let pairs: [(String, AnalyticsValue, AnalyticsValue)] = [
            ("voice_commands", .bool(old.voiceCommandsEnabled), .bool(new.voiceCommandsEnabled)),
            ("voice_hints",
             .bool(QuizSettings.voiceHintsVisible(override: old.voiceHintsEnabled)),
             .bool(QuizSettings.voiceHintsVisible(override: new.voiceHintsEnabled))),
            ("auto_confirm", .bool(old.autoConfirmEnabled), .bool(new.autoConfirmEnabled)),
            ("thinking_seconds", .int(old.thinkingTime), .int(new.thinkingTime)),
            ("auto_advance", .int(old.autoAdvanceDelay), .int(new.autoAdvanceDelay)),
            ("reveal_mode", .string(old.answerRevealMode.rawValue), .string(new.answerRevealMode.rawValue)),
            ("recording_sounds", .bool(old.recordingSoundsEnabled), .bool(new.recordingSoundsEnabled)),
        ]
        for (setting, before, after) in pairs where before != after {
            trackAnalytics(.settingChanged(setting: setting, value: after))
        }
    }

    func trackAnswerSubmitted(_ inputMode: AnswerInputMode, questionId: String?) {
        let isRetry = attemptLedger.noteAnswerAttempt(questionId: questionId)
        let latencyMs = attemptLedger.latency.consumeLatencyMs(
            questionId: questionId, isRetry: isRetry, voice: inputMode == .voice
        )
        trackAnalytics(.answerSubmitted(
            inputMode: inputMode, questionId: questionId, isRetry: isRetry, latencyMs: latencyMs
        ))
    }
}
