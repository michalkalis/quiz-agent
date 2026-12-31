//
//  ComponentSamples+Quiz.swift
//  HangsTests
//
//  #188 track C: quiz chrome, voice bars and Home cards — see
//  ComponentSnapshotTests.
//

import Foundation
@testable import Hangs
import SwiftUI

nonisolated extension ComponentSample {
    static var quiz: [ComponentSample] { chrome + voice + home }

    private static var chrome: [ComponentSample] {
        [
            // #198: the logo-less row of the screens past Home.
            ComponentSample("topBar.close") {
                HangsTopBar { HangsNavChip(icon: "xmark", label: "Close") {} }
            },
            ComponentSample("progressHeader.default") { HangsQuizProgressHeader(category: "Geography", current: 3, total: 10) },
            // #194 C2: the question screen prints the category on its card chip,
            // so its header is one row — segments + counter.
            ComponentSample("progressHeader.noCategory") { HangsQuizProgressHeader(current: 3, total: 10) },
            ComponentSample("progressHeader.recording") {
                HangsQuizProgressHeader(category: "Geography", current: 3, total: 10, isRecording: true)
            },
            ComponentSample("progressBar.default") { HangsProgressBar(progress: 0.3) },
            ComponentSample("questionPrompt.default") { HangsQuestionPrompt(text: "What is the capital of France?") },
            ComponentSample("questionPrompt.longText") {
                HangsQuestionPrompt(text: "Ktorý európsky štát má najdlhšie pobrežie, ak nerátame zámorské územia a ostrovy?")
            },
            // #194 B2: the category card — one sample per text colour rule
            // (white on cobalt, ink on yellow); #198.4: a custom pack in its own
            // palette colour with the "Custom pack" chip.
            ComponentSample("deckCard.question") {
                HangsDeckCard(style: Theme.Hangs.Category.style(for: "geography-world"), categoryName: "Zemepis") {
                    Text(verbatim: "Ktoré mesto je hlavným mestom Austrálie?").font(.hangsDisplay(40))
                }
                .frame(height: 260)
            },
            ComponentSample("deckCard.resultSticker") {
                HangsDeckCard(style: Theme.Hangs.Category.style(for: "sports"), categoryName: "Šport") {
                    HangsAnswerSticker(text: "Jedenásť")
                }
                .frame(height: 180)
            },
            // #224: the calm card the solo result sits on (neutral surface, category dot).
            ComponentSample("deckCard.calmResult") {
                HangsDeckCard(style: Theme.Hangs.Category.style(for: "sports"), categoryName: "Šport", isCalm: true) {
                    Text(verbatim: "Jedenásť").font(.hangsDisplay(34))
                }
                .frame(height: 180)
            },
            ComponentSample("deckCard.customPack") {
                let pack = DeckIdentity(category: "general", packId: "pack-slovak-castles")
                HangsDeckCard(style: pack.style, categoryName: pack.chipName) {
                    Text(verbatim: "Na ktorom hrade sa natáčal Nosferatu?").font(.hangsDisplay(28))
                }
                .frame(height: 200)
            },
            ComponentSample("controlPill.default") {
                QuizControlPill(isMuted: false, isPaused: false, isPauseEnabled: true, onMute: {}, onPause: {})
            },
            ComponentSample("controlPill.mutedPaused") {
                QuizControlPill(isMuted: true, isPaused: true, isPauseEnabled: true, onMute: {}, onPause: {})
            },
            ComponentSample("controlPill.pauseDisabled") {
                QuizControlPill(isMuted: false, isPaused: false, isPauseEnabled: false, onMute: {}, onPause: {})
            },
            // Silent mode (founder 2026-11-22): nothing to mute, pause alone.
            ComponentSample("controlPill.silent") {
                QuizControlPill(isMuted: true, isPaused: false, isPauseEnabled: true, onMute: nil, onPause: {})
            },
            ComponentSample("reviewBadge.pendingReview") { ReviewBadge(badge: "pending_review") },
            ComponentSample("reviewBadge.machineTranslation") { ReviewBadge(badge: "translation_machine", filled: true) },
            ComponentSample("reviewBadge.englishFallback") { ReviewBadge(badge: "en_fallback") },
            ComponentSample("provenanceRow.default") {
                QuestionProvenanceRow(question: Question.preview, isEnabled: true, horizontalPadding: 0)
            },
        ]
    }

    private static var voice: [ComponentSample] {
        [
            ComponentSample("spellingHint.default") { AnswerSpellingHint() },
        ]
    }

    private static var home: [ComponentSample] {
        [
            ComponentSample("planCard.free") { HomePlanCard(usage: usage(status: "none")) },
            ComponentSample("planCard.freeWithCredits") { HomePlanCard(usage: usage(status: "none", credits: 100)) },
            ComponentSample("planCard.subscriber") { HomePlanCard(usage: usage(status: "active", premium: true)) },
            ComponentSample("planCard.grace") { HomePlanCard(usage: usage(status: "grace", premium: true)) },
            ComponentSample("planCard.expired") { HomePlanCard(usage: usage(status: "expired")) },
            // 2026-11-21 free tier split: voice answers left (D2), and the
            // question screen's once-a-month notice (D1).
            ComponentSample("planCard.freeVoice") { HomePlanCard(usage: usage(status: "none", voiceRemaining: 12)) },
            ComponentSample("planCard.freeVoiceSpent") { HomePlanCard(usage: usage(status: "none", voiceRemaining: 0)) },
            ComponentSample("voiceLimitNotice.default") { VoiceLimitNotice(onPlus: {}) },
            ComponentSample("voiceLimitNotice.voiceOnly") { VoiceLimitNotice(voiceOnly: true, onPlus: {}) },
            // #256 voice-only limit: voice answers instead of questions.
            ComponentSample("planCard.voiceOnlyFree") { HomePlanCard(usage: voiceOnly(usage(status: "none"), remaining: 87, limit: 100)) },
            ComponentSample("planCard.voiceOnlyPlus") { HomePlanCard(usage: voiceOnly(usage(status: "active", premium: true), remaining: 870, limit: 1000)) },
            ComponentSample("planCard.voiceOnlySpent") { HomePlanCard(usage: voiceOnly(usage(status: "none"), remaining: 0, limit: 100)) },
        ]
    }

    private static func voiceOnly(_ base: UsageInfo, remaining: Int, limit: Int) -> UsageInfo {
        var usage = base
        usage.voiceOnly = true
        usage.monthlyVoiceLimit = limit
        usage.monthlyVoiceUsed = limit - remaining
        usage.monthlyVoiceRemaining = remaining
        return usage
    }

    private static func usage(status: String, premium: Bool = false, credits: Int = 0, voiceRemaining: Int? = nil) -> UsageInfo {
        let resetsAt = Date().addingTimeInterval(12 * 86400 + 12 * 3600)
        return UsageInfo(
            userId: "snapshot-subject",
            isPremium: premium,
            questionsUsed: 12,
            questionsLimit: premium ? 1000 : 30,
            remaining: premium ? 870 : 18,
            resetsAt: ISO8601DateFormatter().string(from: resetsAt),
            subscriptionStatus: status,
            creditBalance: credits,
            voiceAnswersUsed: voiceRemaining.map { 30 - $0 },
            voiceAnswersLimit: voiceRemaining.map { _ in 30 },
            voiceAnswersRemaining: voiceRemaining
        )
    }
}
