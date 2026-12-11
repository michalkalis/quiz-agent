//
//  TimedExplanationsAtEndTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-10, beta 97): a Timed game does not explain each
//  question as it goes; the explanations wait on the final screen, where every
//  question of the round is a row that opens to its explanation and source.
//  The Relaxed (untimed) game keeps its per-question explanation.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("#257 Timed game: explanations at the end, not after each question")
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

    /// WHY: the per-question result must not carry the explanation, its source or
    /// any spoken explanation in a Timed game, and must be unchanged when untimed.
    @Test("per-question result: no explanation or source, nothing spoken, only when timed", arguments: [true, false])
    func resultExplainsOnlyWhenUntimed(timed: Bool) async {
        let rig = makeRig(quick: timed)
        rig.network.mockResponse = response(.incorrect)
        await rig.vm.resubmitAnswer("Lyon")
        await pumpUntil({ rig.vm.quizState.isShowingResult }, "no result after the answer")
        #expect(rig.vm.resultShowsExplanation == !timed)
        #expect(rig.vm.readsExplanationOnResult == !timed)
        if timed {
            #expect(rig.network.synthesizedTexts.isEmpty, "a Timed game spoke something after the answer")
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
