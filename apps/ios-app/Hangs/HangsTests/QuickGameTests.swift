//
//  QuickGameTests.swift
//  HangsTests
//
//  #224.8 — "Quick quiz". The founder wants a faster mode for people who skip
//  a lot: after "Next" the next question comes at once, with only a brief note
//  of the right answer. The skip request itself must still go out, or the free
//  quota, stats and analytics would drift from what the player did; answered
//  questions and the default (off) flow must stay exactly as they were.
//

import Clocks
import Combine
import Foundation
@testable import Hangs
import Testing

@MainActor
private func response(_ result: Evaluation.EvaluationResult, next: Question? = Fixtures.makeQuestion(id: "q_next", text: "Next question?"), phase: String = "asking") -> QuizResponse {
    QuizResponse(
        success: true,
        message: "Input processed",
        session: Fixtures.makeQuizSession(phase: phase),
        currentQuestion: next,
        evaluation: Evaluation(
            userAnswer: result == .skipped ? "" : "Test",
            result: result,
            points: result == .correct ? 1.0 : 0.0,
            correctAnswer: "1989",
            questionId: "q_001",
            explanation: "Because.",
            headlineAnswer: nil
        ),
        feedbackReceived: [],
        audio: nil
    )
}

@MainActor
private struct Rig {
    let vm: QuizViewModel
    let network: MockNetworkService
    let analytics = MockAnalyticsClient()
    let clock = TestClock<Duration>()
    var states: StateLog

    /// Every state the quiz passes through, in order.
    @MainActor final class StateLog {
        var seen: [QuizState] = []
        var bag = Set<AnyCancellable>()
    }

    init(quick: Bool, result: Evaluation.EvaluationResult = .skipped) {
        network = Fixtures.makeFullMockNetwork()
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock),
            analytics: analytics
        )
        // The advance's audio settle is a hardware wait, not a quiz timer
        // (#180 track A): collapse it, and the mock's playback, so the flow
        // is reached in scheduler turns. The quiz clock above stays parked.
        vm.settleClock = AnyClock(ImmediateClock())
        network.mockResponse = response(result)
        vm.settings.quickGame = quick
        vm.currentSession = Fixtures.makeQuizSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.quizState = .askingQuestion
        let log = StateLog()
        vm.$quizState.sink { log.seen.append($0) }.store(in: &log.bag)
        states = log
    }

    /// The advance's audio settle is collapsed (`settleClock`), so the only
    /// thing left to wait for is task scheduling: a turn-bounded pump. A flow
    /// that never gets there still fails, via the caller's assertions.
    func waitUntil(_ predicate: @MainActor () -> Bool) async {
        await pumpUntil(predicate, turns: 5000)
    }
}

@Suite("Quick quiz (#224.8)")
@MainActor
struct QuickGameTests {
    @Test("a skip goes straight to the next question and never enters a result state")
    func quickSkipHasNoResultScreen() async {
        let rig = Rig(quick: true)
        await rig.vm.skipQuestion()
        await rig.waitUntil { rig.vm.quizState == .askingQuestion && rig.vm.currentQuestion?.id == "q_next" }

        #expect(rig.vm.currentQuestion?.id == "q_next")
        #expect(!rig.states.seen.contains { $0.isShowingResult }, "the player would see the explanation the mode exists to skip")
    }

    @Test("the skip request still reaches the server, for the question that was skipped")
    func quickSkipStillCallsTheBackend() async {
        let rig = Rig(quick: true)
        await rig.vm.skipQuestion()
        #expect(rig.network.submitTextInputCallCount == 1, "no request would mean no quota, stats or recap row")
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.network.capturedTextInputQuestionId == "q_001")
    }

    @Test("the next question shows the right answer of the skipped one, then the note leaves by itself")
    func noteShowsTheAnswerAndExpires() async {
        let rig = Rig(quick: true)
        await rig.vm.skipQuestion()
        await rig.waitUntil { rig.vm.quizState == .askingQuestion }
        #expect(rig.vm.quickSkipNote == "1989")

        await rig.clock.advance(by: QuizViewModel.quickSkipNoteDuration - .milliseconds(1))
        #expect(rig.vm.quickSkipNote == "1989", "gone early: the player has no time to read it")
        await rig.clock.advance(by: .milliseconds(1))
        await Task.yield()
        #expect(rig.vm.quickSkipNote == nil, "a note that stays would cover the next question")
    }

    @Test("a tap or swipe on the note removes it at once, without waiting for the timer")
    func dismissClearsTheNoteAtOnce() async {
        let rig = Rig(quick: true)
        rig.vm.showQuickSkipNote("1989")
        #expect(rig.vm.quickSkipNote == "1989")
        rig.vm.dismissQuickNote()
        #expect(rig.vm.quickSkipNote == nil, "the player asked for it gone; it must not linger for 4 s")
    }

    @Test("the dismissed note's timer cannot clear the next note")
    func dismissedTimerLeavesANewerNoteAlone() async {
        let rig = Rig(quick: true)
        rig.vm.showQuickSkipNote("1989")
        await rig.clock.advance(by: .seconds(2))
        rig.vm.dismissQuickNote()
        rig.vm.showQuickSkipNote("2001")
        // Past the FIRST note's deadline, before the second one's.
        await rig.clock.advance(by: QuizViewModel.quickSkipNoteDuration - .seconds(2) + .milliseconds(1))
        await Task.yield()
        #expect(rig.vm.quickSkipNote == "2001", "an old timer ate the newer note before it could be read")
        await rig.clock.advance(by: .seconds(2))
        await Task.yield()
        #expect(rig.vm.quickSkipNote == nil, "the newer note keeps its own auto-dismiss")
    }

    @Test("dismissing with no note on screen does nothing")
    func dismissWithoutNoteIsANoOp() async {
        let rig = Rig(quick: true)
        rig.vm.dismissQuickNote()
        #expect(rig.vm.quickSkipNote == nil)
    }

    /// WHY (#260, founder 2026-12-13): the player chose to leave the question,
    /// so no result screen interrupts the next one in ANY mode; the request
    /// still goes out (quota, stats, recap row) and only Timed keeps the note.
    @Test("an explicit skip never shows a result screen, in Voice on/off and Timed on/off",
          arguments: [(true, true), (true, false), (false, true), (false, false)])
    func explicitSkipNeverShowsAResult(voice: Bool, timed: Bool) async {
        let rig = Rig(quick: timed)
        rig.vm.settings.silentMode = !voice
        await rig.vm.skipQuestion()
        await rig.waitUntil { rig.vm.quizState == .askingQuestion && rig.vm.currentQuestion?.id == "q_next" }
        #expect(rig.vm.currentQuestion?.id == "q_next")
        #expect(!rig.states.seen.contains { $0.isShowingResult }, "the player skipped; a result would hold them back")
        #expect(rig.network.submitTextInputCallCount == 1, "the skip must still be counted by the server")
        #expect(rig.vm.recapEntries.last?.wasSkipped == true, "the recap must still list it as skipped")
        #expect(rig.vm.quickSkipNote == (timed ? "1989" : nil), "only Timed shows the small note")
    }

    /// WHY: the Skip voice command and the no-answer sheet reach the same
    /// `submitSkip`, so they must be as result-free as the button.
    @Test("a skip through submitSkip (voice command, no-answer sheet) shows no result either", arguments: [false, true])
    func submitSkipShowsNoResult(timed: Bool) async {
        let rig = Rig(quick: timed)
        await rig.vm.submitSkip()
        await rig.waitUntil { rig.vm.quizState == .askingQuestion && rig.vm.currentQuestion?.id == "q_next" }
        #expect(rig.vm.currentQuestion?.id == "q_next")
        #expect(!rig.states.seen.contains { $0.isShowingResult })
    }

    @Test("an answered question still shows its result in the quick quiz")
    func answersStillShowResults() async {
        let rig = Rig(quick: true, result: .incorrect)
        await rig.vm.submitSkip() // any submit path lands in handleQuizResponse
        #expect(rig.vm.quizState.isShowingResult, "only skips are quick")
        #expect(rig.vm.quickSkipNote == nil)
    }

    @Test("skipping the last question ends the set instead of showing a note")
    func lastSkipFinishes() async {
        let rig = Rig(quick: true)
        rig.network.mockResponse = response(.skipped, next: nil, phase: "finished")
        await rig.vm.skipQuestion()
        await rig.waitUntil { rig.vm.quizState == .finished }
        #expect(rig.vm.quizState == .finished)
    }

    @Test("every skip reports the mode, and flipping the switch is reported once")
    func analyticsCarryTheMode() async {
        let rig = Rig(quick: false)
        rig.vm.setQuickGame(true)
        rig.vm.setQuickGame(true)
        await rig.vm.skipQuestion()
        #expect(rig.analytics.events == [.quickGameChanged(enabled: true), .questionSkipped(quick: true)])
    }
}
