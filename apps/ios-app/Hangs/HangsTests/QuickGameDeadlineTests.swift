//
//  QuickGameDeadlineTests.swift
//  HangsTests
//
//  #253.1 (founder 2026-11-29/30): the quick game has a hard deadline and no
//  pause. By voice, an answer window that ends without an answer times the
//  question out: it counts as wrong and shows the normal result screen (#260,
//  founder 2026-12-13), with no "Think more." and no Again / Skip sheet. A
//  silent quick game gives the time the player chose on Home (founder
//  2026-12-10; before: 5 s for multiple choice, 15 s for a typed answer) from
//  the question's first frame, and a typed answer not sent yet goes out when
//  the time runs out. (The keyboard that opened by itself is
//  covered in SilentModeTests.)
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#253.1 quick game: a hard deadline and no pause")
@MainActor
struct QuickGameDeadlineTests {
    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let audio: MockAudioService
        let silence: MockSilenceDetectionService
        let analytics: MockAnalyticsClient
        let clock: TestClock<Duration>
    }

    private func makeRig(quick: Bool = true, silent: Bool, question: Question = Fixtures.makeQuestion(id: "q_001")) -> Rig {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        network.mockResponse = Self.response(.skipped)
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let silence = MockSilenceDetectionService()
        let analytics = MockAnalyticsClient()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(clock),
            analytics: analytics
        )
        vm.settings.quickGame = quick
        vm.settings.silentMode = silent
        vm.settings.thinkingTime = 10
        vm.recordingCoordinator.speechStartWindow = 60
        vm.recordingCoordinator.deadAirCap = 60
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.quizState = .askingQuestion
        return Rig(vm: vm, network: network, audio: audio, silence: silence, analytics: analytics, clock: clock)
    }

    private static func response(_ result: Evaluation.EvaluationResult) -> QuizResponse {
        QuizResponse(
            success: true,
            message: "",
            session: Fixtures.makeQuizSession(),
            currentQuestion: Fixtures.makeQuestion(id: "q_next", text: "Next question?"),
            evaluation: Evaluation(
                userAnswer: result == .skipped ? "" : "Pari",
                result: result,
                points: 0,
                correctAnswer: "1989",
                questionId: "q_001",
                explanation: "Because."
            ),
            feedbackReceived: [],
            audio: nil
        )
    }

    /// The time ran out (#260, founder 2026-12-13): the skip request went out,
    /// the question counts wrong and the player sees the normal result screen
    /// (correct answer, explanation, source) as for any answer, not a 4 s note
    /// over the next question; the round then continues.
    private func expectTimedOut(_ rig: Rig, mode: QuickTimeoutMode, kind: ResultQuestionKind, retried: Bool = false) async {
        await pumpUntil({ rig.vm.quizState.isShowingResult }, "no result screen after the time ran out")
        #expect(rig.network.submitTextInputCallCount == 1)
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.vm.quickSkipNote == nil, "the result screen replaces the note")
        #expect(rig.vm.resultEvaluation?.isCorrect == false, "the result must read as a miss")
        #expect(rig.vm.resultEvaluation?.wasSkipped == false, "it must not read as a skip the player chose")
        #expect(rig.vm.resultEvaluation?.correctAnswer == "1989")
        #expect(rig.vm.sessionIncorrectCount == 1, "a question whose time ran out must count as wrong")
        #expect(rig.vm.recapEntries.last?.wasSkipped == false, "the end of the round would list it as skipped")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: mode, kind: kind, draftSent: false, retried: retried)))
        #expect(!rig.analytics.events.contains(.questionSkipped(quick: true)), "the player did not skip")
        rig.vm.taskBag.cancelAll()
        await rig.vm.proceedToNextQuestion()
        #expect(rig.vm.quizState == .askingQuestion && rig.vm.currentQuestion?.id == "q_next", "the round must go on")
    }

    // MARK: - By voice

    /// WHY: the founder's hard deadline, with one chance to repeat. No "Think
    /// more.", no think window again, no sheet. Until #263.7 — beta feedback
    /// 2026-12-14 the FIRST miss timed the question out; the founder then
    /// asked for the one "didn't catch that" re-ask in the quick game too,
    /// also after silence. So the first miss reopens the mic and only the
    /// second miss on the question is the end of its time, counted once.
    @Test("voice: a miss gets one re-ask; the second miss times the question out, no thinking again", arguments: [false, true])
    func voiceSilenceTimesOut(heardSpeech: Bool) async throws {
        let rig = makeRig(silent: false)
        rig.network.submitVoiceAnswerError = NetworkError.serverError(statusCode: 400, message: "speech not understood")
        let miss = {
            if heardSpeech { rig.vm.recordingCoordinator.noteSpeechStarted() }
            rig.silence.simulateAnswerAudio(Data(count: 16000))
            await rig.vm.recordingCoordinator.stopRecordingAndSubmit()
        }

        await rig.vm.toggleRecording()
        await miss()
        await pumpUntil({ rig.vm.quizState == .recording && rig.silence.isAnswerCaptureActive }, "the re-ask never reopened the mic")
        #expect(rig.network.synthesizedTexts == [SpokenPrompt.didNotCatch.text(language: .english)])
        #expect(rig.network.submitTextInputCallCount == 0, "the first miss timed the question out")
        #expect(rig.vm.thinkingTimeCountdown == 0, "the think window ran again under the re-ask")
        let code: AnswerMissCode = heardSpeech ? .notUnderstood : .silence
        #expect(rig.analytics.events.contains(.answerRetry(quick: true, code: code, heardSpeech: heardSpeech, outcome: .retry)))

        await miss()
        await expectTimedOut(rig, mode: .voice, kind: .open, retried: true)
        #expect(rig.network.synthesizedTexts.count == 1, "a second re-ask in a quick game")
        #expect(rig.vm.showAnswerConfirmation == false, "the Again / Skip sheet in a quick game")
        #expect(rig.analytics.events.contains(.answerRetry(quick: true, code: code, heardSpeech: heardSpeech, outcome: .timeout)))
        #expect(rig.analytics.events.count(where: { if case .quickAnswerTimedOut = $0 { true } else { false } }) == 1,
                "the time ran out more than once")
        #expect(rig.vm.attemptLedger.invariantViolations.isEmpty)
    }

    /// WHY: the control. With explanations a silent window opens the
    /// no-answer sheet (#251) and waits there; nothing is skipped or counted.
    @Test("voice with explanations: silence opens the sheet, nothing is skipped")
    func explanationsOpenTheSheet() async {
        let rig = makeRig(quick: false, silent: false)
        rig.network.submitVoiceAnswerError = NetworkError.serverError(statusCode: 400, message: "speech not understood")

        await rig.vm.toggleRecording()
        rig.silence.simulateAnswerAudio(Data(count: 16000))
        await rig.vm.recordingCoordinator.stopRecordingAndSubmit()

        await pumpUntil({ rig.vm.noAnswerCaptured && rig.vm.showAnswerConfirmation }, "the sheet never opened")
        #expect(rig.network.submitTextInputCallCount == 0)
        #expect(rig.vm.quickSkipNote == nil)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: typing in a quick game by voice does not stop the clock (it did
    /// before, F3), and the window's end sends the typed answer instead of
    /// opening the mic over it.
    @Test("voice: typing keeps the clock running and its end sends the typed answer, no mic")
    func voiceTypingSendsAtDeadline() async {
        let rig = makeRig(silent: false)
        rig.network.mockResponse = Self.response(.incorrect)
        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "no think window")

        rig.vm.beginTypingAnswer()
        rig.vm.noteTypedDraft("Pari")
        await rig.clock.advance(by: .milliseconds(9999))
        #expect(rig.network.submitTextInputCallCount == 0, "sent before the time ran out")
        await rig.clock.advance(by: .milliseconds(2))

        await pumpUntil({ rig.network.submitTextInputCallCount == 1 }, "the typed answer never went out")
        #expect(rig.network.capturedTextInputInput == "Pari")
        #expect(rig.silence.isAnswerCaptureActive == false, "the mic opened over the typed answer")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .voice, kind: .open, draftSent: true, retried: false)))
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - Silent

    /// The chosen time of the silent tests: neither the old 5 s / 15 s nor the voice think time.
    private static let chosen = 20

    /// WHY (founder 2026-12-10): a silent timed game runs on the seconds the
    /// player chose on Home, counted from the question's first frame (no
    /// reading pause), with the countdown on screen.
    @Test("silent: multiple choice has the chosen time, then the question counts wrong")
    func silentChoiceDeadline() async {
        let rig = makeRig(silent: true, question: Question.previewMCQ)
        rig.vm.settings.thinkingTime = Self.chosen
        rig.network.mockResponse = Self.response(.skipped)

        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == Self.chosen }, "no countdown of the chosen time on screen")
        #expect(rig.vm.answerWindowTotal == Self.chosen, "the countdown's line would drain against another time")

        await rig.clock.advance(by: .milliseconds(Self.chosen * 1000 - 1))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early")
        await rig.clock.advance(by: .milliseconds(2))

        await expectTimedOut(rig, mode: .silent, kind: .mcq)
    }

    /// WHY: a typed answer gets the same chosen time, and an empty field is a timeout.
    @Test("silent: a typed answer has the chosen time; nothing typed counts wrong")
    func silentTypedDeadlineEmpty() async {
        let rig = makeRig(silent: true)
        rig.vm.settings.thinkingTime = Self.chosen
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == Self.chosen }, "no countdown of the chosen time on screen")
        #expect(rig.vm.answerWindowTotal == Self.chosen)

        rig.vm.beginTypingAnswer()
        await rig.clock.advance(by: .milliseconds(Self.chosen * 1000 - 1))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early, or typing held a clock that must run")
        await rig.clock.advance(by: .milliseconds(2))

        await expectTimedOut(rig, mode: .silent, kind: .open)
    }

    /// WHY: the player typed but did not send; what they typed is their
    /// answer (as the game together does, #249.3).
    @Test("silent: what is typed but not sent goes out when the chosen time runs out")
    func silentTypedDeadlineSendsDraft() async {
        let rig = makeRig(silent: true)
        rig.vm.settings.thinkingTime = Self.chosen
        rig.network.mockResponse = Self.response(.incorrect)
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        rig.vm.beginTypingAnswer()
        rig.vm.noteTypedDraft("  Pari ")

        await rig.clock.advance(by: .seconds(Self.chosen))

        await pumpUntil({ rig.network.submitTextInputCallCount == 1 }, "the typed answer never went out")
        #expect(rig.network.capturedTextInputInput == "Pari")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .silent, kind: .open, draftSent: true, retried: false)))
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: with explanations a silent question keeps no time limit.
    @Test("silent with explanations: no countdown, nothing runs out")
    func silentExplanationsHasNoDeadline() async {
        let rig = makeRig(quick: false, silent: true)
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await rig.clock.advance(by: .seconds(120))
        #expect(rig.vm.answerWindowTotal == 0)
        #expect(rig.network.submitTextInputCallCount == 0)
        #expect(rig.vm.quizState == .askingQuestion)
    }

    // MARK: - No pause

    /// WHY (founder): the quick game has no pause, on the toolbar or by
    /// toggling; with explanations it stays.
    @Test("the quick game has no pause; with explanations it does", arguments: [true, false])
    func pauseOnlyWithExplanations(quick: Bool) async throws {
        let rig = makeRig(quick: quick, silent: false)
        rig.vm.togglePause()
        #expect(rig.vm.isPaused == !quick)
        rig.vm.togglePause()

        let view = QuestionView(viewModel: rig.vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            if quick {
                #expect(throws: (any Error).self, "a pause button in the quick game") {
                    try tree.find(viewWithAccessibilityIdentifier: "question.pause")
                }
            } else {
                #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "question.pause") }
            }
        }
        rig.vm.taskBag.cancelAll()
    }
}
