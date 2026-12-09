//
//  AcceptAnswerTests.swift
//  HangsTests
//
//  #255 step 255.5 (players can report a problem with a question): a point
//  for an answer that was not accepted. After a report that says "My answer
//  should have counted", the thank-you on the result screen carries one
//  button. Under every bad network the player keeps a way out (Next) and a
//  way to try again, and the point never lands twice or on the wrong quiz.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#255.5 a point for an answer that was not accepted")
@MainActor
struct AcceptAnswerTests {
    private func report(
        reasons: [QuestionReportReason] = [.answerRejected],
        screen: QuestionReportScreen = .result,
        questionId: String = "q_wrong",
        inRoom: Bool? = nil
    ) -> PendingQuestionReport {
        PendingQuestionReport(sessionId: "s1", questionId: questionId, reasons: reasons, text: nil, screen: screen, inRoom: inRoom)
    }

    // MARK: - When the offer applies

    /// WHY: the server refuses the point in these cases (409); offering a
    /// button that can only fail would be a lie to the player, and in a game
    /// together the host's own sheet already owns the moment.
    @Test("the offer needs a solo, non-daily result with a wrong verdict and the reason ticked")
    func offerConditions() {
        func applies(
            _ report: PendingQuestionReport,
            shown: String? = "q_wrong",
            verdict: Evaluation.EvaluationResult? = .incorrect,
            daily: Bool = false
        ) -> Bool {
            AcceptAnswerOffer.applies(report: report, resultQuestionId: shown, verdict: verdict, isDailyChallenge: daily)
        }
        #expect(applies(report()), "the plain case: wrong answer, reason ticked, from the result")
        #expect(applies(report(reasons: [.wrongFact, .answerRejected])), "other reasons beside it are fine")

        #expect(!applies(report(), daily: true), "daily challenge: the server never gives the point")
        #expect(!applies(report(inRoom: true)), "a game together has its own sheet")
        #expect(!applies(report(screen: .question)), "from the question screen the player has not seen the verdict")
        #expect(!applies(report(), verdict: .correct), "a right answer has nothing to take")
        #expect(!applies(report(), verdict: .skipped), "a skip was never an answer")
        #expect(!applies(report(reasons: [.wrongFact, .unclear])), "without the reason the player did not say it should have counted")
        #expect(!applies(report(reasons: [])), "a bare flag is not a claim")
        #expect(!applies(report(), shown: nil), "no result on screen")
        #expect(!applies(report(), shown: "q_next"), "the quiz moved on to another question")
    }

    // MARK: - The result screen's state

    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let analytics: MockAnalyticsClient
        let clock: TestClock<Duration>
        let store: MockPersistenceStore
    }

    /// A solo quiz showing the wrong-answer result of `q_wrong`, through the
    /// real capture path so the recap ledger and tallies are as in the app.
    private func makeRig(verdict: Evaluation.EvaluationResult = .incorrect) async -> Rig {
        let network = Fixtures.makeFullMockNetwork()
        let analytics = MockAnalyticsClient()
        let clock = TestClock()
        let store = MockPersistenceStore()
        let vm = QuizViewModel(
            networkService: network,
            audioService: MockAudioService(),
            persistenceStore: store,
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock),
            analytics: analytics
        )
        vm.settings.isMuted = true
        let session = Fixtures.makeQuizSession()
        vm.currentSession = session
        vm.quizStats = QuizStats(currentStreak: 3, bestStreak: 3, totalCorrect: 5, totalAnswered: 8, totalQuizzes: 1)
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_wrong")
        vm.quizState = .processing
        await vm.handleQuizResponse(QuizResponse(
            success: true, message: "ok", session: session,
            currentQuestion: Fixtures.makeQuestion(id: "q_next"),
            evaluation: Evaluation(userAnswer: "Gerlach", result: verdict, points: 0, correctAnswer: "Gerlachovský štít", questionId: "q_wrong", explanation: nil),
            feedbackReceived: [], audio: nil
        ))
        network.acceptAnswerResult = AcceptAnswerResult(result: .correct, selfAccepted: true, score: 1, answeredCount: 1)
        return Rig(vm: vm, network: network, analytics: analytics, clock: clock, store: store)
    }

    private func outcomes(_ rig: Rig) -> [AnswerAcceptOutcome] {
        rig.analytics.tracked.compactMap { if case let .answerAcceptTapped(outcome) = $0.event { outcome } else { nil } }
    }

    /// WHY: the live quiz applies the same rule with its own state: a result
    /// of the reported question on screen, not the daily challenge.
    @Test("the live quiz offers only for the wrong result of the reported question")
    func liveQuizApplies() async {
        let rig = await makeRig()
        #expect(rig.vm.acceptAnswerApplies(to: report()))
        #expect(!rig.vm.acceptAnswerApplies(to: report(questionId: "q_other")))
        rig.vm.quizState = .askingQuestion
        #expect(!rig.vm.acceptAnswerApplies(to: report()), "a report from the question screen's moment: no result shows")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the founder's flow. One tap and the answer counts: the result
    /// reads right, the score has the point, and the final summary lists the
    /// question as an ordinary right one.
    @Test("taking the point turns the result right and counts it in the score and the summary")
    func success() async throws {
        let rig = await makeRig()
        #expect(rig.vm.score == 0)
        rig.vm.offerAcceptAnswer(for: report())
        #expect(rig.vm.visibleAcceptAnswerOffer == .offered(questionId: "q_wrong"))

        await rig.vm.acceptAnswer()?.value

        #expect(rig.network.acceptAnswerCalls.map(\.questionId) == ["q_wrong"])
        #expect(rig.vm.resultEvaluation?.result == .correct)
        #expect(rig.vm.resultIsSelfAccepted, "the result screen carries the small mark")
        #expect(rig.vm.score == 1)
        #expect(rig.vm.sessionCorrectCount == 1)
        #expect(rig.vm.sessionIncorrectCount == 0)
        #expect(try #require(rig.vm.recapEntries.first).isCorrect, "the summary counts it as right")
        #expect(rig.vm.visibleAcceptAnswerOffer == nil, "the pill goes away")
        #expect(outcomes(rig) == [.ok])
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the founder's decision is that the accepted point counts everywhere
    /// like a correct answer: the lifetime stats on the phone (streak, best
    /// streak, accuracy) must read as if the answer had been right at once,
    /// and survive a relaunch, so the value must be saved, not only held.
    @Test("taking the point corrects the lifetime stats and saves them")
    func successCorrectsStats() async {
        let rig = await makeRig()
        #expect(rig.store.stats.currentStreak == 0, "the wrong answer broke the streak of 3")
        rig.vm.offerAcceptAnswer(for: report())

        await rig.vm.acceptAnswer()?.value

        let expected = QuizStats(currentStreak: 4, bestStreak: 4, totalCorrect: 6, totalAnswered: 9, totalQuizzes: 1)
        #expect(rig.vm.quizStats == expected)
        #expect(rig.store.stats == expected, "persisted, not only in memory")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: a point that the server did not give must not leak into the
    /// stats: failure and refusal leave them exactly as the wrong answer did.
    @Test("a failed or refused call leaves the lifetime stats untouched")
    func failureKeepsStats() async {
        let rig = await makeRig()
        let afterWrong = rig.store.stats
        rig.network.acceptAnswerErrors = [URLError(.timedOut), NetworkError.serverError(statusCode: 409, message: "no")]
        rig.vm.offerAcceptAnswer(for: report())

        await rig.vm.acceptAnswer()?.value
        await rig.vm.acceptAnswer()?.value

        #expect(rig.vm.quizStats == afterWrong)
        #expect(rig.store.stats == afterWrong)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the call can take a while on a bad network. The button must show
    /// it is working and refuse a second tap (no double point), while Next
    /// stays usable: the player is never stuck on this screen.
    @Test("a held call disables the button, Next still works, and the point lands later")
    func heldCall() async throws {
        let rig = await makeRig()
        rig.vm.offerAcceptAnswer(for: report())
        let hold = rig.network.hold(.acceptAnswer)

        let task = rig.vm.acceptAnswer()
        await pumpUntil({ hold.heldCount == 1 }, "the call never went out")
        #expect(rig.vm.visibleAcceptAnswerOffer == .taking(questionId: "q_wrong"))
        #expect(rig.vm.acceptAnswer() == nil, "a second tap while it runs must do nothing")

        rig.vm.continueToNext()
        _ = await advanceUntil(rig.clock, step: .milliseconds(100), limit: .seconds(2), {
            !rig.vm.quizState.isShowingResult
        }, "Next did not leave the result while the call was held")
        #expect(rig.vm.visibleAcceptAnswerOffer == nil, "the offer belongs to the result it was made on")

        hold.release()
        await task?.value
        #expect(rig.network.acceptAnswerCalls.count == 1)
        #expect(rig.vm.score == 1, "the point the server gave still counts")
        #expect(try #require(rig.vm.recapEntries.first).isCorrect)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: a failure (timeout, 5xx) must not eat the claim or hide the
    /// button: the player sees the failure line and can try again.
    @Test("a failed call keeps the offer with a failure line and a retry that works")
    func failureThenRetry() async {
        let rig = await makeRig()
        rig.network.acceptAnswerErrors = [URLError(.timedOut), NetworkError.serverError(statusCode: 500, message: "boom")]
        rig.vm.offerAcceptAnswer(for: report())

        await rig.vm.acceptAnswer()?.value
        #expect(rig.vm.visibleAcceptAnswerOffer == .failed(questionId: "q_wrong"))
        await rig.vm.acceptAnswer()?.value
        #expect(rig.vm.visibleAcceptAnswerOffer == .failed(questionId: "q_wrong"), "a 5xx is a failure too")
        #expect(rig.vm.score == 0, "nothing counted yet")
        #expect(rig.vm.resultEvaluation?.result == .incorrect)

        await rig.vm.acceptAnswer()?.value
        #expect(rig.vm.score == 1)
        #expect(rig.vm.resultEvaluation?.result == .correct)
        #expect(outcomes(rig) == [.failed, .failed, .ok])
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: 409 and 404 mean the server says the point cannot be given;
    /// nothing the player can do, so the offer goes away without an error.
    @Test("a 409 or 404 hides the offer quietly and changes nothing", arguments: [409, 404])
    func refused(statusCode: Int) async {
        let rig = await makeRig()
        rig.network.acceptAnswerErrors = [NetworkError.serverError(statusCode: statusCode, message: "no")]
        rig.vm.offerAcceptAnswer(for: report())

        await rig.vm.acceptAnswer()?.value

        #expect(rig.vm.visibleAcceptAnswerOffer == nil)
        #expect(rig.vm.score == 0)
        #expect(rig.vm.resultEvaluation?.result == .incorrect)
        #expect(!rig.vm.resultIsSelfAccepted)
        #expect(outcomes(rig) == [.refused])
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - The screen

    /// WHY: the pill must never hide Next, and after the point the screen
    /// shows the mark and the right verdict, with no offer left.
    @Test("the pill sits beside Next; after the point the chip shows and the pill is gone")
    func screen() async throws {
        let rig = await makeRig()
        rig.vm.offerAcceptAnswer(for: report())

        let offered = ResultView(viewModel: rig.vm, debugSurfaces: false)
        try await ViewHosting.host(offered) {
            _ = try offered.inspect().find(viewWithAccessibilityIdentifier: "result.acceptOffer.button")
            _ = try offered.inspect().find(viewWithAccessibilityIdentifier: "result.continue")
            #expect(throws: (any Error).self) { try offered.inspect().find(viewWithAccessibilityIdentifier: "result.acceptedChip") }
        }

        await rig.vm.acceptAnswer()?.value
        let accepted = ResultView(viewModel: rig.vm, debugSurfaces: false)
        try await ViewHosting.host(accepted) {
            _ = try accepted.inspect().find(viewWithAccessibilityIdentifier: "result.acceptedChip")
            #expect(throws: (any Error).self) { try accepted.inspect().find(viewWithAccessibilityIdentifier: "result.acceptOffer.button") }
        }
        rig.vm.taskBag.cancelAll()
    }
}

@Suite("#255.5 QuizStats correction for an accepted answer")
struct AcceptAnswerStatsTests {
    /// WHY: the founder wants the accepted point to count like a right answer
    /// from the start; if the correction only added a point but left the streak
    /// broken, the player's lifetime streak would silently disagree with the
    /// server's score and with a player who answered right at once.
    @Test("a wrong answer corrected to right equals recording it right in the first place")
    func correctionEqualsRightFromTheStart() {
        var corrected = QuizStats(currentStreak: 3, bestStreak: 3, totalCorrect: 5, totalAnswered: 8, totalQuizzes: 1)
        var direct = corrected
        direct.recordAnswer(isCorrect: true)

        let before = corrected.currentStreak
        corrected.recordAnswer(isCorrect: false)
        corrected.correctLastAnswerToCorrect(streakBefore: before)

        #expect(corrected == direct)
        #expect(corrected.currentStreak == 4)
        #expect(corrected.totalCorrect == 6, "one more right answer")
        #expect(corrected.totalAnswered == 9, "the answer was already counted once; not twice")
        #expect(corrected.bestStreak == 4, "the corrected streak passed the old best")
    }

    /// WHY: a correction must never lower an all-time record.
    @Test("the best streak stays when the corrected streak does not exceed it")
    func bestStreakKept() {
        var stats = QuizStats(currentStreak: 1, bestStreak: 9, totalCorrect: 5, totalAnswered: 8, totalQuizzes: 1)
        stats.recordAnswer(isCorrect: false)
        stats.correctLastAnswerToCorrect(streakBefore: 1)
        #expect(stats.currentStreak == 2)
        #expect(stats.bestStreak == 9)
    }
}
