//
//  QuickGameDeadlineTests.swift
//  HangsTests
//
//  #253.1 (founder 2026-11-29/30): the quick game has a hard deadline and no
//  pause. By voice, an answer window that ends without an answer times the
//  question out: it counts as wrong, the right answer shows briefly and the
//  next question comes, with no "Think more." and no Again / Skip sheet. A
//  silent quick game gives 5 s for multiple choice and 15 s for a typed
//  answer from the question's first frame, and a typed answer not sent yet
//  goes out when the time runs out. (The keyboard that opened by itself is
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

    /// The time ran out: the skip went out, the question counts wrong and the
    /// note names the right answer as a timeout. Before the advance's real-time
    /// audio settle, so no wall-clock wait.
    private func expectTimedOut(_ rig: Rig, mode: QuickTimeoutMode, kind: ResultQuestionKind) async {
        await pumpUntil({ rig.vm.quickSkipNote != nil }, "no note after the time ran out")
        #expect(rig.network.submitTextInputCallCount == 1)
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.vm.quickSkipNote == "1989")
        #expect(rig.vm.quickNoteTimedOut, "the note says Skipped for a question the player never left")
        #expect(rig.vm.sessionIncorrectCount == 1, "a question whose time ran out must count as wrong")
        #expect(rig.vm.recapEntries.last?.wasSkipped == false, "the end of the round would list it as skipped")
        #expect(!rig.vm.quizState.isShowingResult, "the quick game shows no result screen for it")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: mode, kind: kind, draftSent: false)))
        #expect(!rig.analytics.events.contains(.questionSkipped(quick: true)), "the player did not skip")
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - By voice

    /// WHY: the founder's hard deadline. The answer window heard nothing: no
    /// "Think more.", no new window, no sheet; the question is over.
    @Test("voice: an answer window that heard nothing times the question out, no thinking again", arguments: [false, true])
    func voiceSilenceTimesOut(heardSpeech: Bool) async throws {
        let rig = makeRig(silent: false)
        rig.network.submitVoiceAnswerError = NetworkError.serverError(statusCode: 400, message: "speech not understood")

        await rig.vm.toggleRecording()
        if heardSpeech { rig.vm.recordingCoordinator.noteSpeechStarted() }
        rig.silence.simulateAnswerAudio(Data(count: 16000))
        await rig.vm.recordingCoordinator.stopRecordingAndSubmit()

        await expectTimedOut(rig, mode: .voice, kind: .open)
        #expect(!rig.audio.playedData.contains(PhasePrompt.thinkMore.audio(language: .english) ?? Data()), "'Think more.' in a quick game")
        #expect(rig.network.synthesizedTexts.isEmpty, "the retry hint in a quick game")
        #expect(rig.vm.showAnswerConfirmation == false, "the Again / Skip sheet in a quick game")
        #expect(rig.vm.attemptLedger.invariantViolations.isEmpty)
    }

    /// WHY: the control. With explanations a silent window still goes back
    /// to thinking, as #243.4 decided; nothing is skipped.
    @Test("voice with explanations: silence still goes back to thinking")
    func explanationsKeepThinkingAgain() async {
        let rig = makeRig(quick: false, silent: false)
        rig.network.submitVoiceAnswerError = NetworkError.serverError(statusCode: 400, message: "speech not understood")

        await rig.vm.toggleRecording()
        rig.silence.simulateAnswerAudio(Data(count: 16000))
        await rig.vm.recordingCoordinator.stopRecordingAndSubmit()

        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "no fresh think window")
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
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .voice, kind: .open, draftSent: true)))
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - Silent

    /// WHY: 5 s for multiple choice, counted from the question's first frame
    /// (no reading pause), with the countdown on screen.
    @Test("silent: multiple choice has 5 s, then the question counts wrong")
    func silentChoiceDeadline() async {
        let rig = makeRig(silent: true, question: Question.previewMCQ)
        rig.network.mockResponse = Self.response(.skipped)

        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == 5 }, "no 5 s countdown on screen")
        #expect(rig.vm.answerWindowTotal == 5, "the countdown's fill would drain against the voice think time")

        await rig.clock.advance(by: .milliseconds(4999))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early")
        await rig.clock.advance(by: .milliseconds(2))

        await expectTimedOut(rig, mode: .silent, kind: .mcq)
    }

    /// WHY: 15 s for a typed answer, and an empty field is a timeout.
    @Test("silent: a typed answer has 15 s; nothing typed counts wrong")
    func silentTypedDeadlineEmpty() async {
        let rig = makeRig(silent: true)
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == 15 }, "no 15 s countdown on screen")
        #expect(rig.vm.answerWindowTotal == 15)

        rig.vm.beginTypingAnswer()
        await rig.clock.advance(by: .milliseconds(14999))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early, or typing held a clock that must run")
        await rig.clock.advance(by: .milliseconds(2))

        await expectTimedOut(rig, mode: .silent, kind: .open)
    }

    /// WHY: the player typed but did not send; what they typed is their
    /// answer (as the game together does, #249.3).
    @Test("silent: what is typed but not sent goes out when the 15 s run out")
    func silentTypedDeadlineSendsDraft() async {
        let rig = makeRig(silent: true)
        rig.network.mockResponse = Self.response(.incorrect)
        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        rig.vm.beginTypingAnswer()
        rig.vm.noteTypedDraft("  Pari ")

        await rig.clock.advance(by: .seconds(15))

        await pumpUntil({ rig.network.submitTextInputCallCount == 1 }, "the typed answer never went out")
        #expect(rig.network.capturedTextInputInput == "Pari")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .silent, kind: .open, draftSent: true)))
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
