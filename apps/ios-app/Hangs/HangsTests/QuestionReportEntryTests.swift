//
//  QuestionReportEntryTests.swift
//  HangsTests
//
//  #255 (founder 2026-12-02): the report is a row in the quiz ⋯ menu of the
//  question and the result screen, in every build (App Store included), and
//  opening it stops the time: the think window, the quick game's clock and
//  the result's auto-advance stand still until the sheet closes.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#255 Report a problem: the ⋯ row and the held question")
@MainActor
struct QuestionReportEntryTests {
    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let analytics: MockAnalyticsClient
        let clock: TestClock<Duration>
    }

    private func makeRig(quick: Bool = false, silent: Bool = false, question: Question = Question.preview) -> Rig {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let analytics = MockAnalyticsClient()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock),
            analytics: analytics
        )
        vm.settings.quickGame = quick
        vm.settings.silentMode = silent
        vm.settings.thinkingTime = 10
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.quizState = .askingQuestion
        return Rig(vm: vm, network: network, analytics: analytics, clock: clock)
    }

    private func entry(sent: @escaping (PendingQuestionReport) -> Void = { _ in }) -> QuestionReportEntry {
        QuestionReportEntry { questionId, text, screen in
            QuestionReportViewModel(sessionId: "s1", questionId: questionId, questionText: text, screen: screen, networkService: nil, onSend: sent)
        }
    }

    // MARK: - The row

    /// WHY: the App Store variant has no tester rows, and the report must
    /// still be there: it is the player's one way to report a question.
    @Test("the row is in the menu without the tester rows (App Store look), on top with them")
    func rowInEveryBuild() throws {
        let store = QuizOverflowMenu(onSettings: {}, onReportQuestion: {})
        #expect(throws: Never.self) { try store.inspect().find(viewWithAccessibilityIdentifier: "report.entry") }
        #expect(throws: (any Error).self) { try store.inspect().find(viewWithAccessibilityIdentifier: "rating.entry") }

        let tester = QuizOverflowMenu(onSettings: {}, onReportQuestion: {}, onFeedback: {}, onRateQuestion: {})
        let ids = try tester.inspect().findAll(where: { (try? $0.accessibilityIdentifier()) != nil })
            .compactMap { try? $0.accessibilityIdentifier() }
        let report = try #require(ids.firstIndex(of: "report.entry"))
        #expect(report < (ids.firstIndex(of: "feedback.entry") ?? .max))
        #expect(report < (ids.firstIndex(of: "rating.entry") ?? .max), "the tester rows stay below the report")
    }

    /// WHY: a tap on the row opens the sheet from the question screen,
    /// counts `question_report_opened` and holds the question.
    @Test("question screen: the row opens the sheet, is counted and holds the question")
    func questionScreenOpens() async throws {
        let rig = makeRig()
        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "the think window never started")

        let view = QuestionView(viewModel: rig.vm, reportEntry: entry())
        try await ViewHosting.host(view) {
            try view.inspect().find(viewWithAccessibilityIdentifier: "report.entry").button().tap()
            await pumpUntil({ rig.vm.isPaused }, "opening the report did not hold the question")
            await rig.clock.advance(by: .seconds(60))
            #expect(rig.vm.quizState == .askingQuestion, "the mic opened behind the report")
        }
        #expect(rig.analytics.events.contains(.questionReportOpened(screen: .question)))
        rig.vm.quizTimersController.cancelThinkingTime()
    }

    /// WHY: without the entry (a test host, or no quiz) there is no row.
    @Test("no entry, no row")
    func noEntryNoRow() throws {
        let rig = makeRig()
        let view = QuestionView(viewModel: rig.vm)
        #expect(throws: (any Error).self) { try view.inspect().find(viewWithAccessibilityIdentifier: "report.entry") }
    }

    // MARK: - Time stands still

    /// WHY: closing the sheet is the player coming back to the question; it
    /// goes on with the seconds it had left, then the mic opens as before.
    @Test("closing the report continues the think window from its remainder")
    func closeResumes() async {
        let rig = makeRig()
        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "the think window never started")
        await rig.clock.advance(by: .seconds(4))

        rig.vm.questionReportOpened(screen: .question)
        await rig.clock.advance(by: .seconds(60))
        #expect(rig.vm.quizState == .askingQuestion)
        rig.vm.questionReportClosed()

        #expect(!rig.vm.isPaused)
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 6 }, "the think window must continue from 6 s")
        await rig.clock.advance(by: .milliseconds(6100))
        await pumpUntil({ rig.vm.quizState == .recording }, "the remainder ran out but the mic never opened")
        rig.vm.quizTimersController.cancelAutoStopRecordingTimer()
    }

    /// WHY (founder 2026-12-02): in the quick game the time stops while the
    /// report sheet covers the question, although the quick game has no
    /// pause button; closing it gives back exactly the time that was left.
    @Test("quick game: the chosen 10 s clock stands while the report is open and goes on after")
    func quickGameClockStops() async {
        let rig = makeRig(quick: true, silent: true, question: Question.previewMCQ)
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == 10 }, "no 10 s countdown (the seconds chosen on Home)")
        await rig.clock.advance(by: .seconds(7))

        rig.vm.questionReportOpened(screen: .question)
        await rig.clock.advance(by: .seconds(60))
        #expect(rig.network.submitTextInputCallCount == 0, "the time ran out behind the report sheet")
        #expect(rig.vm.quizState == .askingQuestion)

        rig.vm.questionReportClosed()
        await pumpUntil({ rig.vm.answerWindowRemaining == 3 }, "the clock must go on from 3 s")
        await rig.clock.advance(by: .milliseconds(2999))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early after the report closed")
        await rig.clock.advance(by: .milliseconds(2))
        await pumpUntil({ rig.network.submitTextInputCallCount == 1 }, "the clock never ran out after the report closed")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: a pause the player chose stays theirs; the report closing must
    /// not un-pause it.
    @Test("a quiz the player paused stays paused after the report closes")
    func playerPauseSurvives() async {
        let rig = makeRig()
        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "the think window never started")
        rig.vm.togglePause()

        rig.vm.questionReportOpened(screen: .question)
        rig.vm.questionReportClosed()

        #expect(rig.vm.isPaused)
        rig.vm.quizTimersController.cancelThinkingTime()
    }
}
