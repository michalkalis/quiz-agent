//
//  TimedExplanationsAtEndTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-10, beta 97): the final screen's rows carry each
//  question's explanation and source. #260 (founder 2026-12-13): the result
//  after each question shows them too, in every mode; only the reading aloud
//  is for Voice on and Timed off.
//

import Clocks
import Foundation
@testable import Hangs
import Testing
import ViewInspector

@Suite("#257/#260 explanations on every result and on the final screen")
@MainActor
struct TimedExplanationsAtEndTests {
    private func makeRig(quick: Bool) -> (vm: QuizViewModel, network: MockNetworkService) {
        let network = Fixtures.makeFullMockNetwork()
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock()),
            analytics: MockAnalyticsClient()
        )
        vm.settings.quickGame = quick
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Question.preview
        vm.quizState = .askingQuestion
        return (vm, network)
    }

    private func response(_ result: Evaluation.EvaluationResult) -> QuizResponse {
        QuizResponse(
            success: true, message: "",
            session: Fixtures.makeQuizSession(),
            currentQuestion: Fixtures.makeQuestion(id: "q_next", text: "Next question?"),
            evaluation: Evaluation(
                userAnswer: result == .skipped ? "" : "Lyon", result: result, points: 0,
                correctAnswer: "Paris", questionId: Question.preview.id,
                explanation: "Paris has been the capital since the 10th century."
            ),
            feedbackReceived: [], audio: nil
        )
    }

    /// WHY (#260, founder 2026-12-13): the explanation and its source are on every
    /// result, whatever the Voice and Timed tiles say; only the reading aloud
    /// depends on them (Voice on and Timed off).
    @Test("per-question result: explanation and source always shown, read aloud only with Voice on and Timed off",
          arguments: [(true, true), (true, false), (false, true), (false, false)])
    func resultExplainsInEveryMode(voice: Bool, timed: Bool) async throws {
        let rig = makeRig(quick: timed)
        rig.vm.settings.silentMode = !voice
        rig.network.mockResponse = response(.incorrect)
        await rig.vm.resubmitAnswer("Lyon")
        await pumpUntil({ rig.vm.quizState.isShowingResult }, "no result after the answer")
        #expect(rig.vm.readsExplanationOnResult == (voice && !timed))
        if !(voice && !timed) {
            #expect(rig.network.synthesizedTexts.isEmpty, "the explanation was spoken outside Voice on + Timed off")
        }
        let view = ResultView(viewModel: rig.vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self, "the explanation is missing from the result") {
                try tree.find(viewWithAccessibilityIdentifier: "result.explanation")
            }
            #expect(throws: Never.self, "the source is missing from the result") {
                try tree.find(viewWithAccessibilityIdentifier: "result.source")
            }
            if timed {
                #expect(throws: (any Error).self, "Timed must not gain a control on the result") {
                    try tree.find(viewWithAccessibilityIdentifier: "result.hearIt")
                }
            }
        }
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the explanations the result drops must be on the final screen, for an
    /// answered, a skipped and a timed-out question alike.
    @Test("the round's rows carry explanation and source: answered and skipped", arguments: [Evaluation.EvaluationResult.incorrect, .skipped])
    func recapRowsCarryTheExplanation(result: Evaluation.EvaluationResult) async {
        let rig = makeRig(quick: true)
        rig.network.mockResponse = response(result)
        if result == .skipped {
            await rig.vm.submitSkip(timedOut: true)
        } else {
            await rig.vm.resubmitAnswer("Lyon")
        }
        await pumpUntil({ !rig.vm.recapEntries.isEmpty }, "no row for the question")
        let row = rig.vm.recapEntries.last
        #expect(row?.explanation == "Paris has been the capital since the 10th century.")
        #expect(row?.sourceUrl == Question.preview.sourceUrl)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: a server that sends the explanation on the question only must still
    /// give the row its explanation (the result card falls back the same way).
    @Test("a row falls back to the question's own explanation")
    func rowFallsBackToQuestionExplanation() {
        let evaluation = Evaluation(
            userAnswer: "Lyon", result: .incorrect, points: 0, correctAnswer: "Paris",
            questionId: Question.preview.id, explanation: nil
        )
        let entry = RecapEntry(number: 1, question: Question.preview, evaluation: evaluation)
        #expect(entry.explanation == Question.preview.explanation)
        #expect(entry.explanation != nil)
    }
}
