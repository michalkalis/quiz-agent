//
//  CompletionViewInspectorTests.swift
//  HangsTests
//
//  #52 task 52.12 — Quiz-Complete view bound to QuizCompleteSummary (NPlqf frame).
//
//  Why these tests matter:
//  - The view's `summary` property must derive from QuizCompleteSummary.from(...)
//    rather than inline viewModel fields; a drift there would show stale values.
//  - The breakdown card shows Correct / Incorrect / Skipped (#200: the round's skipped
//    questions were counted nowhere); neither "Accuracy" nor the legacy "Avg points".
//  - Structural: the "Skipped" row label must be present in the tree; "Accuracy" and
//    "Avg points" must not.
//

import Foundation
@testable import Hangs
import Testing
import ViewInspector

// MARK: - Summary binding

@MainActor
@Suite("CompletionView — QuizCompleteSummary binding")
struct CompletionViewSummaryTests {
    private func makeViewModel(
        score: Double, answered: Int, correct: Int, incorrect: Int
    ) -> QuizViewModel {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentSession = Fixtures.session(score: score, answered: answered)
        vm.sessionCorrectCount = correct
        vm.sessionIncorrectCount = incorrect
        vm.quizStats = QuizStats(
            currentStreak: 0,
            bestStreak: 3,
            totalCorrect: correct,
            totalAnswered: answered,
            totalQuizzes: 1
        )
        vm.quizState = .finished
        return vm
    }

    @Test("summary counts come from per-session tallies, not the score (54.13)")
    func summaryCountsFromTallies() {
        // Fractional score (partial credit): counts must NOT be derived from it.
        let vm = makeViewModel(score: 7.5, answered: 10, correct: 7, incorrect: 2)
        let view = CompletionView(viewModel: vm)
        #expect(view.summary.correctCount == 7)
        #expect(view.summary.incorrectCount == 2)
        #expect(view.summary.displayScore == "7.5")
    }

    @Test("summary.sessionAccuracyPercent = 70 for 7/10")
    func summaryAccuracy() {
        let vm = makeViewModel(score: 7, answered: 10, correct: 7, incorrect: 3)
        let view = CompletionView(viewModel: vm)
        #expect(abs(view.summary.sessionAccuracyPercent - 70.0) < 0.01)
    }

    @Test("summary.totalQuestions uses settings.numberOfQuestions fallback when session is nil")
    func summaryTotalQuestionsFromSettings() {
        let vm = makeViewModel(score: 5, answered: 8, correct: 5, incorrect: 3)
        // The shared helper seeds a session (#113 T7 derived counters); this
        // test pins the nil-session fallback, so drop it and pick a total that
        // cannot coincide with the Fixtures.session default (10).
        vm.currentSession = nil
        vm.settings.numberOfQuestions = 7
        let view = CompletionView(viewModel: vm)
        #expect(view.summary.totalQuestions == 7)
    }
}

// MARK: - Structural: breakdown rows in view tree

@MainActor
@Suite("CompletionView — breakdown card structure (NPlqf)")
struct CompletionViewBreakdownTests {
    @Test("'Skipped' label renders in the breakdown card, 'Accuracy' does not (#200)")
    func skippedRowReplacesAccuracy() async throws {
        let vm: QuizViewModel = {
            let v = QuizViewModel(
                networkService: MockNetworkService(),
                audioService: MockAudioService(),
                persistenceStore: MockPersistenceStore(),
                silenceDetectionService: MockSilenceDetectionService()
            )
            v.currentSession = Fixtures.session(score: 8, answered: 10)
            v.quizState = .finished
            return v
        }()
        let view = CompletionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let breakdown = try tree.find(viewWithAccessibilityIdentifier: "completion.breakdown").text().string()
            #expect(breakdown.contains("Skipped"))
            #expect(throws: (any Error).self) {
                try tree.find(text: "Accuracy")
            }
        }
    }

    @Test("'Avg points' label does NOT render (replaced by the breakdown)")
    func avgPointsRowAbsent() async throws {
        let vm: QuizViewModel = {
            let v = QuizViewModel(
                networkService: MockNetworkService(),
                audioService: MockAudioService(),
                persistenceStore: MockPersistenceStore(),
                silenceDetectionService: MockSilenceDetectionService()
            )
            v.currentSession = Fixtures.session(score: 8, answered: 10)
            v.quizState = .finished
            return v
        }()
        let view = CompletionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self) {
                try tree.find(text: "Avg points")
            }
        }
    }
}

// MARK: - Close button accessibility

// Why this test matters: the icon-only close chip used to fall back to the SF Symbol
// name, so VoiceOver read "xmark" instead of a localized "Close"/"Zavri".
@MainActor
@Suite("CompletionView — close button a11y label")
struct CompletionViewCloseLabelTests {
    @Test("close chip speaks 'Close', never the SF Symbol name")
    func closeChipHasLocalizedLabel() async throws {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentSession = Fixtures.session(score: 8, answered: 10)
        vm.quizState = .finished
        let view = CompletionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let close = try view.inspect().find(viewWithAccessibilityIdentifier: "completion.close")
            let label = try close.find(ViewType.Button.self).accessibilityLabel().string()
            #expect(label == "Close")
            #expect(label != "xmark")
        }
    }
}

// MARK: - Soft upsell (#94 third paywall touchpoint)

// Why these tests matter: the upsell must fire only at the "almost out" moment
// for free users — showing it to premium users (or with healthy quota) would
// nag paying customers; hiding it entirely loses the highest-intent conversion
// touchpoint the founder approved 2026-07-11.
@MainActor
@Suite("CompletionView — free-quota upsell (#94)")
struct CompletionViewUpsellTests {
    // `isPremium` stays false for a subscriber: that is what the server sends
    // (the legacy flag has no writer); Plus is carried by the status alone.
    private func makeUsage(subscriber: Bool, remaining: Int?) -> UsageInfo {
        UsageInfo(
            userId: "test-user",
            isPremium: false,
            questionsUsed: 25,
            questionsLimit: subscriber ? 1000 : 30,
            remaining: remaining,
            resetsAt: "2099-01-01T08:00:00.000Z",
            subscriptionStatus: subscriber ? "active" : "none",
            creditBalance: 0
        )
    }

    private func makeViewModel(usage: UsageInfo?) -> QuizViewModel {
        let network = MockNetworkService()
        network.stubbedUsage = usage
        let vm = QuizViewModel(
            networkService: network,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.usageInfo = usage
        vm.quizState = .finished
        return vm
    }

    @Test("Upsell shows for a free user at 5 or fewer remaining questions")
    func upsellVisibleAtThreshold() {
        for remaining in [5, 3, 0] {
            let view = CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: false, remaining: remaining)))
            #expect(view.upsellRemaining == remaining, "remaining=\(remaining) must show the upsell")
        }
    }

    @Test("Upsell hidden above the threshold, for Trubbo Plus (it would sell them their own plan), and without quota data")
    func upsellHiddenOutsideThreshold() {
        #expect(CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: false, remaining: 6))).upsellRemaining == nil)
        #expect(CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: true, remaining: 2))).upsellRemaining == nil)
        #expect(CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: false, remaining: nil))).upsellRemaining == nil)
        #expect(CompletionView(viewModel: makeViewModel(usage: nil)).upsellRemaining == nil)
    }

    @Test("Upsell card renders 'Get Trubbo Plus' in the hosted tree")
    func upsellCardRenders() async throws {
        let view = CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: false, remaining: 3)))
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(text: "Get Trubbo Plus") }
            #expect(throws: Never.self) { try tree.find(text: "Running low on free questions") }
        }
    }

    @Test("Upsell card absent from the hosted tree when quota is healthy")
    func upsellCardAbsentWhenHealthy() async throws {
        let view = CompletionView(viewModel: makeViewModel(usage: makeUsage(subscriber: false, remaining: 25)))
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self) { try tree.find(text: "Get Trubbo Plus") }
        }
    }
}

// MARK: - Play Again must be a TRACKED quiz start (#133 V15)

// Why this test matters: `beginQuizStart()` registers the start Task in the shared
// `taskBag` under `.quizStart`. A bare `Task { await viewModel.startNewQuiz() }` —
// what this button used to do — is held by nothing, so it outlives
// `resetToHome()`'s `taskBag.cancelAll()`. Tapping "Play Again" and then "Home"
// therefore left an orphan runner that went on to set `currentSession`/
// `currentQuestion` and speak the question's TTS over the Home screen (the
// `.idle → askingQuestion` transition is rejected, but the playback side effect
// still fires).
@MainActor
@Suite("CompletionView — Play Again task tracking (#133 V15)")
struct CompletionViewPlayAgainTests {
    @Test("tapping Play Again registers the start under .quizStart so Home can cancel it")
    func playAgainStartIsTrackedAndCancellable() async throws {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentSession = Fixtures.session(score: 8, answered: 10)
        vm.quizState = .finished
        let view = CompletionView(viewModel: vm)

        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(!vm.taskBag.contains(.quizStart))

            try tree.find(viewWithAccessibilityIdentifier: "completion.playAgain").find(ViewType.Button.self).tap()
            #expect(vm.taskBag.contains(.quizStart),
                    "an untracked Task { } here survives resetToHome()'s cancelAll and speaks TTS on Home")

            vm.resetToHome()
            #expect(!vm.taskBag.contains(.quizStart),
                    "Home must be able to stop the start Play Again just spawned")
        }
    }
}

// MARK: - #248.3 — the round end plays on and shares from the top bar

// Why: the founder (TF 1.3 b92) wanted the next quiz, not "play again", at the
// end of a round, and a quiet screen: Share as an icon where Apple puts it,
// one filled action, Home under it. A friend's round keeps "Send to a friend"
// as its main action (#232).
@MainActor
@Suite("CompletionView — Next quiz and top-bar share (#248.3)")
struct CompletionViewRoundEndLayoutTests {
    private func makeView(sharedQuiz: Bool, friendsRound: Bool = false) -> (CompletionView, QuizViewModel) {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            sharedQuizEnabled: { sharedQuiz }
        )
        vm.currentSession = Fixtures.session(score: 7, answered: 10)
        if friendsRound { vm.activeShare = SharedQuizPlay(token: "tok") }
        vm.quizState = .finished
        return (CompletionView(viewModel: vm), vm)
    }

    private func allTexts<V>(_ tree: InspectableView<V>) -> [String] {
        tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
    }

    @Test("the primary action is Next quiz, not Play Again, and Home stays under it")
    func nextQuizIsPrimary() async throws {
        let (view, vm) = makeView(sharedQuiz: false)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let texts = allTexts(tree)
            #expect(texts.contains("Next quiz"))
            #expect(!texts.contains("Play Again"))
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "completion.home") }
            // Same action as before: a tracked new round (see the V15 suite).
            try tree.find(viewWithAccessibilityIdentifier: "completion.playAgain").find(ViewType.Button.self).tap()
            #expect(vm.taskBag.contains(.quizStart))
            vm.taskBag.cancelAll()
        }
    }

    @Test("share is a top-bar icon with a name, and the old send card is gone")
    func shareIsTopBarIcon() async throws {
        let (view, vm) = makeView(sharedQuiz: true)
        vm.currentSession = Fixtures.makeQuizSession(id: "s_mine")
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let share = try tree.find(viewWithAccessibilityIdentifier: "completion.sendToFriend")
            let label = try share.find(ViewType.Button.self).accessibilityLabel().string()
            #expect(label == "Send to a friend", "an icon-only control must be named")
            #expect(!allTexts(tree).contains("Send to a friend"), "no card or button with the words, only the icon")
        }
    }

    @Test("switch off: no share icon at all")
    func noShareWhenSwitchOff() async throws {
        let (view, _) = makeView(sharedQuiz: false)
        try await ViewHosting.host(view) {
            #expect(throws: (any Error).self) {
                try view.inspect().find(viewWithAccessibilityIdentifier: "completion.sendToFriend")
            }
        }
    }

    @Test("a friend's round keeps Send to a friend as its main button, no Next quiz")
    func friendsRoundKeepsSend() async throws {
        let (view, _) = makeView(sharedQuiz: true, friendsRound: true)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let texts = allTexts(tree)
            #expect(texts.contains("Send to a friend"))
            #expect(!texts.contains("Next quiz"))
        }
    }
}
