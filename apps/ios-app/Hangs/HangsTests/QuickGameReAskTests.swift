//
//  QuickGameReAskTests.swift
//  HangsTests
//
//  #263.7 — beta feedback 2026-12-14 (founder): "give the player a chance to
//  repeat when the answer was not captured". A timed (quick) game now gets
//  the one "didn't catch that" re-ask the untimed game has, silence included;
//  only the second miss on the question times it out
//  (`QuickGameDeadlineTests.voiceSilenceTimesOut`). These tests hold the
//  re-ask to the #235 rule: under every bad condition the player sees
//  progress or a clear error with a way out, never endless waiting.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing

@Suite("#263.7 quick game: one re-ask before the time runs out")
@MainActor
struct QuickGameReAskTests {
    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let silence: MockSilenceDetectionService
        let analytics: MockAnalyticsClient
        let clock: TestClock<Duration>
    }

    private func makeRig(silent: Bool = false) -> Rig {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        network.networkClock = AnyClock(clock)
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
        vm.settings.quickGame = true
        vm.settings.silentMode = silent
        vm.settings.thinkingTime = 10
        vm.recordingCoordinator.speechStartWindow = 60
        vm.recordingCoordinator.deadAirCap = 60
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.quizState = .askingQuestion
        return Rig(vm: vm, network: network, silence: silence, analytics: analytics, clock: clock)
    }

    private static func response(_ result: Evaluation.EvaluationResult) -> QuizResponse {
        QuizResponse(
            success: true,
            message: "",
            session: Fixtures.makeQuizSession(),
            currentQuestion: Fixtures.makeQuestion(id: "q_next", text: "Next question?"),
            evaluation: Evaluation(
                userAnswer: result == .skipped ? "" : "Paris",
                result: result,
                points: result == .correct ? 1 : 0,
                correctAnswer: "Paris",
                questionId: "q_001",
                explanation: "Because."
            ),
            feedbackReceived: [],
            audio: nil
        )
    }

    private var micOpen: (Rig) -> Bool {
        { $0.vm.quizState == .recording && $0.silence.isAnswerCaptureActive }
    }

    /// The first recording comes back as "speech not understood": the miss
    /// the re-ask answers. Returns once the funnel has decided.
    private func firstMiss(_ rig: Rig) async {
        rig.network.submitVoiceAnswerError = NetworkError.serverError(statusCode: 400, message: "speech not understood")
        await rig.vm.toggleRecording()
        rig.vm.recordingCoordinator.noteSpeechStarted()
        rig.silence.simulateAnswerAudio(Data(count: 16000))
        await rig.vm.recordingCoordinator.stopRecordingAndSubmit()
        rig.network.submitVoiceAnswerError = nil
    }

    private func speakAnswer(_ rig: Rig) async {
        rig.vm.recordingCoordinator.noteSpeechStarted()
        rig.silence.simulateAnswerAudio(Data(count: 16000))
        await rig.vm.recordingCoordinator.stopRecordingAndSubmit()
    }

    private func timeoutCount(_ rig: Rig) -> Int {
        rig.analytics.events.count(where: { if case .quickAnswerTimedOut = $0 { true } else { false } })
    }

    // MARK: - The re-ask works

    /// WHY: the point of the founder's decision. The repeated answer is graded
    /// like any answer; nothing of the miss counts against the player.
    @Test("miss → re-ask → a good answer is graded normally")
    func reAskThenGoodAnswerIsGraded() async {
        let rig = makeRig()
        rig.network.mockResponse = Self.response(.correct)
        await firstMiss(rig)
        await pumpUntil({ micOpen(rig) }, "the re-ask never reopened the mic")

        await speakAnswer(rig)
        await pumpUntil({ rig.vm.showAnswerConfirmation && !rig.vm.noAnswerCaptured }, "the repeated answer never reached the sheet")
        await rig.vm.confirmAnswer()

        await pumpUntil({ rig.vm.quizState.isShowingResult }, "no result for the repeated answer")
        #expect(rig.vm.resultEvaluation?.isCorrect == true, "the repeated answer must be graded as given")
        #expect(rig.vm.sessionIncorrectCount == 0, "the miss counted against the player")
        #expect(rig.network.submitTextInputCallCount == 0, "a skip went out")
        #expect(timeoutCount(rig) == 0, "the time ran out on a question that was answered")
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - The re-ask line on a bad network

    enum LineCondition: String, CaseIterable {
        case slow, failed
    }

    /// WHY: the mic stays shut while "didn't catch that" plays. A line that
    /// hangs (held) must not keep it shut past its 3 s bound, and a line that
    /// fails must not keep it shut at all: a silent re-ask beats a dead question.
    @Test("re-ask line slow or failed: the mic still reopens", arguments: LineCondition.allCases)
    func reAskLineSlowOrFailed(condition: LineCondition) async {
        let rig = makeRig()
        var hold: NetworkHold?
        switch condition {
        case .slow: hold = rig.network.hold(.synthesizeSpeech)
        case .failed: rig.network.setNetworkCondition(.offline, for: [.synthesizeSpeech])
        }
        await firstMiss(rig)

        if let hold {
            await pumpUntil({ hold.heldCount == 1 }, "the re-ask line was never asked for")
            await rig.clock.advance(by: .milliseconds(2999))
            #expect(!micOpen(rig), "the mic opened under the line")
            await rig.clock.advance(by: .milliseconds(2))
        }
        await pumpUntil({ micOpen(rig) }, "the mic never reopened after the line")
        #expect(rig.vm.currentQuestion?.id == "q_001", "the re-ask answers the same question")
        hold?.release()
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the quick game has no pause, so ✕ is the way out while the line
    /// hangs. Leaving must land on Home and the mic must never open after.
    @Test("leaving while the re-ask line hangs: Home, and the mic never opens")
    func leaveDuringReAskLine() async {
        let rig = makeRig()
        let hold = rig.network.hold(.synthesizeSpeech)
        await firstMiss(rig)
        await pumpUntil({ hold.heldCount == 1 }, "the re-ask line was never asked for")

        await rig.vm.endQuiz()
        #expect(rig.vm.quizState == .idle, "the player could not leave")
        await rig.clock.advance(by: .seconds(5))
        hold.release()
        for _ in 0 ..< 50 {
            await Task.yield()
        }
        #expect(!rig.silence.isAnswerCaptureActive, "the mic opened after the player left")
        #expect(rig.vm.quizState == .idle)
    }

    // MARK: - The repeated answer on a bad network

    enum UploadCondition: String, CaseIterable {
        case offline, timeout
    }

    /// WHY: the repeated answer's upload follows the same rule as any voice
    /// upload: a clear error with Try again, never "Processing…" forever. It
    /// does not turn into the timeout result: the player answered and the
    /// network failed, and Try again resends that answer for this question.
    @Test("repeated answer offline or timing out: a clear error with Try again", arguments: UploadCondition.allCases)
    func reAskUploadFails(condition: UploadCondition) async {
        let rig = makeRig()
        await firstMiss(rig)
        await pumpUntil({ micOpen(rig) }, "the re-ask never reopened the mic")
        rig.network.setNetworkCondition(condition == .offline ? .offline : .timeout, for: [.submitVoiceAnswer])

        let upload = Task { await speakAnswer(rig) }
        for _ in 0 ..< 60 where !rig.vm.quizState.isError {
            await rig.clock.advance(by: .seconds(1))
        }
        await upload.value

        #expect(rig.vm.quizState.isError, "the player was left waiting: \(rig.vm.quizState.label)")
        #expect(rig.vm.activeErrorModel?.retryAction == .retryOperation, "no Try again")
        #expect(rig.network.submitTextInputCallCount == 0, "a skip went out")
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - Leaving the app during the re-ask

    /// WHY: the mic never opens in the background (#171 Track H). A re-ask
    /// whose mic was due while the player was away must not park the question:
    /// back after the answer window, the question has had its chance and is over.
    @Test("backgrounded during the re-ask line, back late: the question times out once")
    func backgroundedDuringReAskLine() async {
        let rig = makeRig()
        let hold = rig.network.hold(.synthesizeSpeech)
        await firstMiss(rig)
        await pumpUntil({ hold.heldCount == 1 }, "the re-ask line was never asked for")

        rig.vm.handleScenePhase(.background)
        hold.release()
        await pumpUntil({ rig.vm.recordingCoordinator.backgroundSuppressedRecordingAt != nil }, "the re-ask's mic was not held back")
        #expect(!rig.silence.isAnswerCaptureActive, "the mic opened in the background")

        await rig.clock.advance(by: .seconds(Int(Config.autoRecordingDuration) + 1))
        rig.vm.handleScenePhase(.active)

        await pumpUntil({ rig.vm.quizState.isShowingResult }, "the question sat with no way on")
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .voice, kind: .open, draftSent: false, retried: true)))
        #expect(timeoutCount(rig) == 1)
        #expect(!rig.silence.isAnswerCaptureActive)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: leaving the app while the re-ask's mic is open drops that
    /// recording (the mic never stays hot in the background). Back, the
    /// question offers the mic again by a tap; nothing is stuck mid-recording.
    @Test("backgrounded while the re-ask's mic is open: back on the question, the mic works")
    func backgroundedDuringReAskRecording() async {
        let rig = makeRig()
        await firstMiss(rig)
        await pumpUntil({ micOpen(rig) }, "the re-ask never reopened the mic")

        rig.vm.handleScenePhase(.background)
        #expect(rig.vm.quizState == .askingQuestion, "stuck in the recording")
        #expect(!rig.silence.isAnswerCaptureActive, "the mic stayed hot in the background")

        rig.vm.handleScenePhase(.active)
        await rig.vm.toggleRecording()
        #expect(micOpen(rig), "the mic did not open on a tap")
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - Silent timed game

    /// WHY: the re-ask is for a spoken answer the app did not catch. A typed
    /// answer the server cannot place (a silent quick game has no other kind)
    /// keeps today's behaviour: the question times out at once, no mic.
    @Test("silent timed game: a typed answer the server cannot place still times out at once")
    func silentTypedMissStillTimesOut() async {
        let rig = makeRig(silent: true)
        rig.network.submitTextInputError = NetworkError.answerNotCaptured(code: .noAnswer, heard: "hmm")

        await rig.vm.resubmitAnswer("hmm")
        rig.network.submitTextInputError = nil

        await pumpUntil({ rig.vm.quizState.isShowingResult }, "no result after the typed miss")
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.network.synthesizedTexts.isEmpty, "a re-ask line in a silent game")
        #expect(!rig.silence.isAnswerCaptureActive)
        #expect(rig.analytics.events.contains(.answerRetry(quick: true, code: .notUnderstood, heardSpeech: true, outcome: .timeout)))
        #expect(rig.analytics.events.contains(.quickAnswerTimedOut(mode: .silent, kind: .open, draftSent: false, retried: false)))
        rig.vm.taskBag.cancelAll()
    }
}
