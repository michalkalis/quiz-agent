//
//  QuizViewModel+VoiceAllowance.swift
//  Hangs
//
//  Free tier split (founder experiment 2026-11-21): a free player gets 150
//  questions a month, of which at most 30 may be answered by voice. Typed and
//  tapped answers do not use the voice answers. Founder decision D1: when they
//  are used up, the app says so ONCE (spoken and on the question screen, with
//  a quiet Plus link) and the quiz goes on by typing and tapping. For the rest
//  of the month the mic never opens by itself and Answer opens the typed
//  field, so the player never meets the refusal again and again. The server
//  is the truth: its 429 `voice_limit_reached`, or `/usage` reporting none
//  left; a fresh `/usage` with voice open again (new month, Plus) lifts it.
//
//  #256 voice-only limit (founder 2026-12-04): with `/usage` saying
//  `voice_only`, the notice stays above the answers on every question while
//  voice is used up (also from the first question), its button opens the
//  offer, and Trubbo Plus is warned once a month before its voice answers
//  start spending Voice pack credits.
//

import Foundation

extension QuizViewModel {
    /// No voice answer this month in this round: the mic stays closed.
    var isVoiceAllowanceSpent: Bool {
        roundLimitsVoice && entitlementReconciler.isVoiceAllowanceSpent
    }

    /// #256: the player chose to finish this quiz without voice.
    var isVoiceOffThisQuiz: Bool {
        guard let id = entitlementReconciler.voiceOffSessionId else { return false }
        return id == currentSession?.id
    }

    /// The mic stays closed for answers: voice used up, or off by choice.
    var isMicClosedForAnswers: Bool {
        isVoiceAllowanceSpent || isVoiceOffThisQuiz
    }

    /// #256: the server runs this build on the voice-only limit.
    var usesVoiceOnlyLimit: Bool {
        usageInfo?.voiceOnly == true
    }

    /// The server limits voice only in a round that draws on the question
    /// quota (`gate_voice_answer`): never a pack, the daily challenge, a quiz
    /// from a friend's link or a round with kids.
    private var roundLimitsVoice: Bool {
        activePack == nil && activeDaily == nil && activeShare == nil && activeFamily == nil
    }

    /// The question on screen carries the voice limit notice: once a month
    /// on the old model, on every question while voice is used up on the
    /// voice-only one (#256).
    var showsVoiceLimitNotice: Bool {
        if usesVoiceOnlyLimit { return isVoiceAllowanceSpent && currentQuestion != nil }
        guard let id = entitlementReconciler.voiceLimitNoticeQuestionId else { return false }
        return id == currentQuestion?.id
    }

    /// The voice answers turned out to be used up: `refusal` is the server's
    /// 429, nil when `/usage` already said so and the mic was not opened. The
    /// notice comes once a month (persisted, so also once across launches).
    func noteVoiceAllowanceSpent(_ refusal: VoiceLimitError?) {
        if let refusal { entitlementReconciler.voiceRefusal = refusal }
        quizTimersController.cancelThinkingTime()
        // #256: voice off by the player's choice, nothing to tell.
        guard entitlementReconciler.isVoiceAllowanceSpent,
              let month = entitlementReconciler.voiceRefusal?.resetsAt ?? usageInfo?.resetsAt,
              persistenceStore.voiceLimitNoticeMonth != month,
              let questionId = currentQuestion?.id
        else { return }
        persistenceStore.setVoiceLimitNoticeMonth(month)
        entitlementReconciler.voiceLimitNoticeQuestionId = questionId
        attemptLedger.record(.prompt, "voiceLimit.notice")
        trackAnalytics(.voiceLimitNoticeShown)
        announceVoiceLimit()
    }

    /// The notice's button. The question stays open under the paywall.
    func openPaywallFromVoiceLimitNotice() {
        presentPaywall(source: .voiceLimit)
    }

    // MARK: - #256 Plus warning

    /// Asked where a question would open the mic: Plus has used all its
    /// monthly voice answers and holds Voice pack credits, and has not been
    /// told this month. True = the warning is up and the mic waits for the
    /// player's choice.
    func presentPlusVoiceWarningIfDue() -> Bool {
        guard roundLimitsVoice, !isVoiceOffThisQuiz,
              let usage = usageInfo, usage.isPlusVoiceOnCredits,
              persistenceStore.plusVoiceWarningMonth != usage.resetsAt
        else { return false }
        persistenceStore.setPlusVoiceWarningMonth(usage.resetsAt)
        entitlementReconciler.showsPlusVoiceWarning = true
        return true
    }

    /// The monthly Plus limit the warning names (from the server).
    var plusMonthlyVoiceLimit: Int {
        usageInfo?.monthlyVoiceLimit ?? 0
    }

    /// The alert closed (SwiftUI may report it before or after the button's
    /// action, so this only hides it).
    func dismissPlusVoiceWarning() {
        entitlementReconciler.showsPlusVoiceWarning = false
    }

    /// "Keep using voice": the question goes on as it would have.
    func continueByVoiceAfterPlusWarning() {
        entitlementReconciler.showsPlusVoiceWarning = false
        startRecordingOrTimer()
    }

    /// "Play without voice": the mic stays closed for the rest of this quiz,
    /// so no credit is spent; the next quiz has voice again.
    func playWithoutVoiceAfterPlusWarning() {
        entitlementReconciler.showsPlusVoiceWarning = false
        entitlementReconciler.voiceOffSessionId = currentSession?.id
    }
}
