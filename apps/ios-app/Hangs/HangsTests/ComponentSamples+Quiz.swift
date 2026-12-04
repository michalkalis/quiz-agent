//
//  ComponentSamples+Quiz.swift
//  HangsTests
//
//  #188 track C: quiz chrome, voice bars, verdicts and Home cards — see
//  ComponentSnapshotTests.
//

import Foundation
@testable import Hangs
import SwiftUI

nonisolated extension ComponentSample {
    static var quiz: [ComponentSample] { chrome + voice + verdicts + home }

    private static var chrome: [ComponentSample] {
        [
            ComponentSample("brandRow.default") { HangsBrandRow() },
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
            ComponentSample("pageIndicator.default") { HangsPageIndicator(pageCount: 4, currentPage: 1) },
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
            ComponentSample("listenBar.command") { ListenBar(mode: .command, commandWords: ["skip", "repeat", "pause"]) },
            ComponentSample("listenBar.commandMatched") {
                ListenBar(mode: .command, feedback: .matched, commandWords: ["skip", "repeat", "pause"])
            },
            ComponentSample("listenBar.commandHearing") {
                ListenBar(mode: .command, feedback: .hearing, commandWords: ["skip", "repeat", "pause"])
            },
            ComponentSample("listenBar.commandRecognizing") {
                ListenBar(mode: .command, feedback: .recognizing, recognizingWord: "„preskoč“…",
                          commandWords: ["skip", "repeat", "pause"])
            },
            ComponentSample("listenBar.answerOpen") { ListenBar(mode: .answer(.open)) },
            ComponentSample("listenBar.slimSlovak") {
                ListenBar(mode: .command, size: .slim, shortCaption: true, language: .slovak)
            },
            ComponentSample("questionListenBar.reading") { QuestionListenBar(phase: .readingQuestion) },
            ComponentSample("questionListenBar.thinking") { QuestionListenBar(phase: .thinking(remaining: 3, total: 5)) },
            ComponentSample("questionListenBar.thinkingDismissable") {
                QuestionListenBar(phase: .thinking(remaining: 27, total: 30), language: .slovak, onDismiss: {})
            },
            // #208.7: the founder's "hears me → processing" on the question
            // screen, where the think caption used to hide both cues.
            ComponentSample("questionListenBar.thinkingHearing") {
                QuestionListenBar(phase: .thinking(remaining: 21, total: 30), feedback: .hearing, language: .slovak)
            },
            ComponentSample("questionListenBar.thinkingProcessing") {
                QuestionListenBar(phase: .thinking(remaining: 20, total: 30), feedback: .recognizing, language: .slovak)
            },
            ComponentSample("questionListenBar.readingRecognizing") {
                QuestionListenBar(phase: .readingQuestion, feedback: .recognizing,
                                  recognizingWord: VoiceCommandLexicon.recognizingCaption(.next, language: .slovak),
                                  language: .slovak)
            },
            // "What the app hears" (founder 2026-11-22): the guess on the
            // strip's small line with its fill, on a bar, and as the quiet
            // line where no bar shows.
            ComponentSample("questionListenBar.thinkingHeard") {
                QuestionListenBar(phase: .thinking(remaining: 21, total: 30), feedback: .hearing,
                                  heard: CommandHeard(command: .repeatQuestion, certainty: 0.6), language: .slovak)
            },
            ComponentSample("listenBar.commandHeard") {
                ListenBar(mode: .command, feedback: .hearing, heard: CommandHeard(command: .again, certainty: 0.6),
                          commandHint: #"Say "again" or a new answer"#)
            },
            ComponentSample("commandHeardLine.partial") {
                CommandHeardLine(heard: CommandHeard(command: .repeatQuestion, certainty: 0.6))
            },
            ComponentSample("commandHeardLine.fired") {
                CommandHeardLine(heard: .fired(.next), language: .slovak)
            },
            ComponentSample("listenBar.commandProcessing") {
                ListenBar(mode: .command, feedback: .recognizing, commandWords: ["skip", "repeat", "pause"])
            },
            ComponentSample("questionListenBar.listeningMCQ") { QuestionListenBar(phase: .listening(.mcq)) },
            ComponentSample("questionListenBar.listeningCountdown") {
                // With the ✕: the countdown and the ✕ each need their own room.
                QuestionListenBar(phase: .listening(.open), answerRemaining: 12, onDismiss: {})
            },
            // TF build 90: the question screen's hints live in the open mic's bar.
            ComponentSample("questionListenBar.listeningSpelling") {
                QuestionListenBar(phase: .listening(.open), answerRemaining: 12, answerNote: .spelling, onDismiss: {})
            },
            ComponentSample("questionListenBar.listeningRetry") {
                QuestionListenBar(phase: .listening(.mcq), answerRemaining: 12, answerNote: .didNotCatch, onDismiss: {})
            },
            ComponentSample("questionListenBar.slimSpelling") {
                QuestionListenBar(phase: .listening(.open), size: .slim, answerRemaining: 12,
                                  answerNote: .spelling, onDismiss: {})
            },
            // #237 (canvas pick L1): commands wait on the speech-recognition
            // permission — the bar's trailing control, with the ✕ beside it.
            ComponentSample("questionListenBar.thinkingTurnOn") {
                QuestionListenBar(phase: .thinking(remaining: 27, total: 30), language: .slovak, onDismiss: {},
                                  commandsAccessory: .turnOn, onTurnOnCommands: {})
            },
            ComponentSample("questionListenBar.readingPreparing") {
                QuestionListenBar(phase: .readingQuestion, language: .slovak, onDismiss: {}, commandsAccessory: .preparing)
            },
            ComponentSample("questionListenBar.readingOpenSettings") {
                QuestionListenBar(phase: .readingQuestion, language: .slovak, onDismiss: {},
                                  commandsAccessory: .openSettings, onOpenSettings: {})
            },
            ComponentSample("questionListenBar.readingTurnOn") {
                QuestionListenBar(phase: .readingQuestion, commandsAccessory: .turnOn, onTurnOnCommands: {})
            },
            ComponentSample("questionListenBar.slimTurnOn") {
                QuestionListenBar(phase: .thinking(remaining: 12, total: 30), size: .slim, language: .slovak,
                                  onDismiss: {}, commandsAccessory: .turnOn, onTurnOnCommands: {})
            },
            ComponentSample("questionListenBar.evaluating") { QuestionListenBar(phase: .evaluating) },
            ComponentSample("questionListenBar.skipping") { QuestionListenBar(phase: .skipping) },
            ComponentSample("spellingHint.default") { AnswerSpellingHint() },
        ]
    }

    private static var verdicts: [ComponentSample] {
        [
            ComponentSample("resultBanner.correct") { HangsResultBanner(kind: .correct) },
            ComponentSample("resultBanner.incorrect") { HangsResultBanner(kind: .incorrect) },
            ComponentSample("inlineBadge.correct") { HangsInlineBadge(kind: .correct) },
            ComponentSample("inlineBadge.incorrect") { HangsInlineBadge(kind: .incorrect) },
        ]
    }

    /// Reset 12½ days out, like the hero Home screen, so the countdown copy is stable.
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
