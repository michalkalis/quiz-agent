//
//  ConfirmationSheetVoiceTests.swift
//  HangsTests
//
//  #185 track D — the answer confirmation sheet listens (car test 2026-09-23,
//  founder decisions of 2026-09-24):
//   5.1 (reversed by #243.5, founder 2026-11-24) anything said on the sheet
//       was a new answer; now the sheet listens for "again" only and any
//       other speech changes nothing;
//   5.2 the countdown starts only once the command listener is live;
//   5.3 (retired 2026-11-22) the "stop" hold and the spoken confirm are gone;
//   plus the no-answer sheet (track B), where "potvrď" used to skip.
//  Time is a `TestClock`; the recognizer and the upload are mocks.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

/// One-shot async gate — holds a mocked call in flight deterministically.
private actor Gate {
    private var isOpen = false
    private var waiters: [CheckedContinuation<Void, Never>] = []

    func wait() async {
        if isOpen { return }
        await withCheckedContinuation { waiters.append($0) }
    }

    func open() {
        isOpen = true
        waiters.forEach { $0.resume() }
        waiters.removeAll()
    }
}

@MainActor
private func drain() async {
    for _ in 0 ..< 30 {
        await Task.yield()
    }
}

@MainActor
private func response(answer: String) -> QuizResponse {
    QuizResponse(
        success: true,
        message: "Answered",
        session: Fixtures.makeQuizSession(id: "test_session_123", phase: "asking"),
        currentQuestion: Fixtures.makeQuestion(id: "q_002", text: "Next?", source: "Next"),
        evaluation: Evaluation(
            userAnswer: answer, result: .correct, points: 1.0,
            correctAnswer: answer, questionId: "q_001", explanation: nil
        ),
        feedbackReceived: ["answer: correct"],
        audio: nil
    )
}

@Suite("#185 the confirmation sheet listens (5.2; #243.5 only \"again\")")
@MainActor
struct ConfirmationSheetVoiceTests {
    private func makeVM(clock: TestClock<Duration>) -> (QuizViewModel, MockSilenceDetectionService, MockNetworkService) {
        let silence = MockSilenceDetectionService()
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let network = Fixtures.makeFullMockNetwork()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(clock)
        )
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.recordingCoordinator.speechStartWindow = 60
        vm.recordingCoordinator.deadAirCap = 60
        return (vm, silence, network)
    }

    /// The sheet for a recorded "Paris", read back, listener live, counting down.
    private func openSheet(_ vm: QuizViewModel, _ silence: MockSilenceDetectionService, answer: String = "Paris") async {
        vm.quizState = .processing
        vm.recordingCoordinator.pendingResponse = response(answer: answer)
        vm.recordingCoordinator.presentVoiceTranscript(answer)
        await pumpUntil({ vm.autoConfirmCountdown == Config.autoConfirmDelaySecs }, "the countdown never started")
        #expect(silence.isListening, "the sheet listens for \"again\"")
    }

    // MARK: - 5.2

    /// WHY (car test): the 5 s countdown started with the listener restart, which
    /// took up to 3 s — "znova" had no time. The countdown must wait for the mic.
    @Test("5.2: no countdown until the command listener is live")
    func countdownWaitsForLiveListener() async {
        let (vm, silence, _) = makeVM(clock: TestClock())
        let gate = Gate()
        silence.onStartListeningSuspend = { await gate.wait() }
        vm.quizState = .processing
        vm.recordingCoordinator.pendingResponse = response(answer: "Paris")

        vm.recordingCoordinator.presentVoiceTranscript("Paris")
        await pumpUntil({ silence.startListeningCallCount >= 1 }, "the listener was never asked to start")
        await drain()
        #expect(vm.autoConfirmCountdown == 0, "the countdown ran on a deaf mic")
        #expect(vm.isAutoConfirmHeld, "a held countdown is waiting, not run out (Again stays tappable)")

        await gate.open()
        await pumpUntil({ vm.autoConfirmCountdown == Config.autoConfirmDelaySecs }, "live listener never started the countdown")
        #expect(vm.isAutoConfirmHeld == false)
    }

    /// WHY: with voice commands OFF no listener is coming — waiting for one
    /// would leave the sheet without its auto-confirm for good.
    @Test("5.2: commands off → the countdown starts without a listener")
    func noListenerNoWait() async {
        let (vm, silence, _) = makeVM(clock: TestClock())
        vm.settings.voiceCommandsEnabled = false
        vm.quizState = .processing
        vm.recordingCoordinator.pendingResponse = response(answer: "Paris")

        vm.recordingCoordinator.presentVoiceTranscript("Paris")
        await pumpUntil({ vm.autoConfirmCountdown == Config.autoConfirmDelaySecs }, "no countdown without commands")
        #expect(silence.isAnswerCaptureActive == false, "no mic, nothing to keep")
    }

    // MARK: - #243.5: only "again"

    /// WHY (#243.5, founder 2026-11-24, reverses #185 5.1): the sheet listens
    /// for "again" only. Anything else said over it — a correction, a passenger,
    /// the radio — changes nothing: no upload, no new attempt, the answer stands
    /// (#260: and is confirmed at once, the player has waited already).
    @Test("#243.5: a spoken non-command changes nothing on the sheet")
    func nonCommandChangesNothing() async {
        let clock = TestClock()
        let (vm, silence, network) = makeVM(clock: clock)
        await openSheet(vm, silence)
        let attempt = vm.currentAttempt

        silence.simulateAnswerAudio(Data(count: 16000))
        silence.simulateCommandTranscript("carling", isFinal: false)
        await pumpUntil({ vm.recordingCoordinator.countdownHold == .speech }, "speech did not hold the countdown")
        silence.simulateCommandTranscript("carling")
        await pumpUntil({ vm.quizState.isShowingResult }, "the old answer was never confirmed")

        #expect(network.submitVoiceAnswerCallCount == 0, "the speech was uploaded as a new answer")
        #expect(vm.resultEvaluation?.userAnswer == "Paris")
        #expect(vm.currentAttempt == attempt, "a new answer attempt was opened")
    }

    /// WHY (founder 2026-11-22): "stop" and "confirm" are no commands any
    /// more; with #243.5 they are not an answer either — just ignored.
    @Test("'stop' and 'confirm' on the sheet change nothing", arguments: ["stop", "confirm"])
    func removedWordsChangeNothing(_ spoken: String) async {
        let (vm, silence, network) = makeVM(clock: TestClock())
        await openSheet(vm, silence)

        silence.simulateAnswerAudio(Data(count: 16000))
        silence.simulateCommandTranscript(spoken)
        // #260: not "again", so the old answer goes out at once, unchanged.
        await pumpUntil({ vm.quizState.isShowingResult }, "the old answer was never confirmed")
        #expect(network.submitVoiceAnswerCallCount == 0)
        #expect(network.submitTextInputCallCount == 0, "'\(spoken)' was sent as a new answer")
        #expect(vm.resultEvaluation?.userAnswer == "Paris")
    }

    /// WHY: "again" is the sheet's one word — it records the answer again.
    @Test("#243.5: 'again' on the sheet records again")
    func againReRecords() async {
        let (vm, silence, _) = makeVM(clock: TestClock())
        await openSheet(vm, silence)
        silence.simulateCommandTranscript("again")
        await pumpUntil({ vm.quizState == .recording }, "'again' did not re-record")
        #expect(vm.showAnswerConfirmation == false)
    }

    /// WHY (#257): the Again button is the sheet's only listening signal. It is lit
    /// while the window is live and flashes when the word fires.
    @Test("#257: Again is lit while the sheet listens and flashes when 'again' fires")
    func againButtonFollowsTheListener() async {
        let (vm, silence, _) = makeVM(clock: TestClock())
        await openSheet(vm, silence)
        #expect(vm.sheetAgainState == .listening)
        silence.simulateCommandTranscript("again")
        await pumpUntil({ vm.sheetAgainState == .recognized }, "the fired command never showed on the button")
        await pumpUntil({ vm.quizState == .recording }, "'again' did not re-record")
    }

    @Test("#257: commands off → Again is a plain button")
    func againButtonPlainWhenCommandsOff() async {
        let (vm, _, _) = makeVM(clock: TestClock())
        vm.settings.voiceCommandsEnabled = false
        vm.quizState = .processing
        #expect(vm.sheetAgainState == .idle)
    }

    /// WHY: silence still confirms — the countdown runs out and the answer is
    /// graded with no word from the player.
    @Test("#243.5: silence on the sheet auto-confirms")
    func silenceAutoConfirms() async {
        let clock = TestClock()
        let (vm, silence, _) = makeVM(clock: clock)
        await openSheet(vm, silence)
        await clock.advance(by: .seconds(Config.autoConfirmDelaySecs + 1))
        await pumpUntil({ vm.quizState.isShowingResult }, "the countdown never confirmed")
        #expect(vm.resultEvaluation?.userAnswer == "Paris")
    }

    /// WHY (#260): the player already waited, and what they said was not
    /// "again" — the answer goes out at once, with no second full window.
    @Test("speech that ends in nothing confirms immediately, without a fresh window")
    func noiseConfirmsAtOnce() async {
        let (vm, silence, _) = makeVM(clock: TestClock())
        await openSheet(vm, silence)

        silence.simulateCommandTranscript("carling", isFinal: false)
        await pumpUntil({ vm.recordingCoordinator.countdownHold == .speech })
        silence.simulateCommandTranscript("hmm")
        // The test clock never advances: only an immediate confirm gets here.
        await pumpUntil({ vm.quizState.isShowingResult }, "noise held the sheet instead of confirming")
        #expect(vm.resultEvaluation?.userAnswer == "Paris")
    }

    /// WHY (founder 2026-11-22): with the confirm command gone, "ok" / "yeah"
    /// said over the sheet are the driver's filler — the old answer stays and
    /// is confirmed (nothing re-records, no new answer is taken).
    @Test("'ok' / 'yeah' on the sheet are noise, the old answer is confirmed", arguments: ["ok", "yeah"])
    func fillerIsNoise(_ spoken: String) async {
        let (vm, silence, network) = makeVM(clock: TestClock())
        await openSheet(vm, silence)

        silence.simulateCommandTranscript("carling", isFinal: false)
        await pumpUntil({ vm.recordingCoordinator.countdownHold == .speech })
        silence.simulateCommandTranscript(spoken)
        await pumpUntil({ vm.quizState.isShowingResult }, "filler held the sheet")
        #expect(network.submitVoiceAnswerCallCount == 0)
        #expect(vm.resultEvaluation?.userAnswer == "Paris")
    }

    /// WHY (#260): a recognizer that never finalizes must not freeze the sheet,
    /// and the player must not wait more than three seconds on it.
    @Test("speech holds the auto-confirm for 3 s at most, then confirms")
    func speechHoldIsBounded() async {
        let clock = TestClock()
        let (vm, silence, _) = makeVM(clock: clock)
        await openSheet(vm, silence)

        silence.simulateCommandTranscript("carling", isFinal: false)
        await pumpUntil({ vm.recordingCoordinator.countdownHold == .speech })
        #expect(RecordingCoordinator.speechHoldLimitSeconds == 3)
        await clock.advance(by: .milliseconds(2999))
        await drain()
        #expect(vm.autoConfirmCountdown == 0)
        #expect(vm.quizState == .processing, "confirmed before the hold ran out")
        await clock.advance(by: .milliseconds(1))
        await pumpUntil({ vm.quizState.isShowingResult }, "the hold never ran out")
    }

    // MARK: - #260/#263 three seconds, no countdown

    /// WHY (#263, car test after #260): one second left no time to say "again".
    /// The window is three seconds from the live listener, and not a tick longer.
    @Test("#263: the answer is confirmed three seconds after the listener is live")
    func windowIsThreeSeconds() async {
        let clock = TestClock()
        let (vm, silence, _) = makeVM(clock: clock)
        await openSheet(vm, silence)
        #expect(Config.autoConfirmWindow == .seconds(3))
        await clock.advance(by: .milliseconds(2999))
        await drain()
        #expect(vm.quizState == .processing, "confirmed before the three-second window")
        await clock.advance(by: .milliseconds(1))
        await pumpUntil({ vm.quizState.isShowingResult }, "the three-second window never confirmed")
    }

    /// WHY (#263): the point of the longer window — a slowly spoken "znova"
    /// 2.5 s after the listener went live still re-records instead of the
    /// answer having been sent already (it was, with the one-second window).
    @Test("#263: 'again' spoken 2.5 s after the listener went live still re-records")
    func slowAgainStillLands() async {
        let clock = TestClock()
        let (vm, silence, network) = makeVM(clock: clock)
        await openSheet(vm, silence)
        await clock.advance(by: .milliseconds(2500))
        await drain()
        #expect(vm.quizState == .processing, "the answer was sent before the player could say again")
        silence.simulateCommandTranscript("again")
        await pumpUntil({ vm.quizState == .recording }, "a late 'again' did not re-record")
        #expect(network.submitVoiceAnswerCallCount == 0)
    }

    /// WHY (#260): a mic that is slow to come up must not make the player wait
    /// on it — four seconds after the read-back the window starts anyway
    /// (then the three-second window: never later than 4 s + 3 s in total).
    @Test("#260: a listener that never comes up delays the window by 4 s at most")
    func deafListenerGraceIsFourSeconds() async {
        let clock = TestClock()
        let (vm, silence, _) = makeVM(clock: clock)
        let gate = Gate()
        silence.onStartListeningSuspend = { await gate.wait() }
        vm.quizState = .processing
        vm.recordingCoordinator.pendingResponse = response(answer: "Paris")
        vm.recordingCoordinator.presentVoiceTranscript("Paris")
        await pumpUntil({ silence.startListeningCallCount >= 1 }, "the listener was never asked to start")
        await clock.advance(by: .milliseconds(3999))
        await drain()
        #expect(vm.autoConfirmCountdown == 0, "the window started before the grace ran out")
        await clock.advance(by: .milliseconds(1))
        await pumpUntil({ vm.autoConfirmCountdown == Config.autoConfirmDelaySecs }, "the grace never started the window")
        await clock.advance(by: .seconds(3))
        await pumpUntil({ vm.quizState.isShowingResult }, "the answer was never confirmed")
        await gate.open()
    }

    /// WHY (#260): "auto-confirm answers" OFF means the player confirms; the
    /// window must never confirm for them.
    @Test("#260: auto-confirm OFF never confirms by itself")
    func autoConfirmOffWaitsForPlayer() async {
        let clock = TestClock()
        let (vm, silence, _) = makeVM(clock: clock)
        vm.settings.autoConfirmEnabled = false
        vm.quizState = .processing
        vm.recordingCoordinator.pendingResponse = response(answer: "Paris")
        vm.recordingCoordinator.presentVoiceTranscript("Paris")
        await pumpUntil({ silence.isListening }, "the sheet never listened")
        await clock.advance(by: .seconds(30))
        await drain()
        #expect(vm.quizState == .processing)
        #expect(vm.autoConfirmCountdown == 0)
    }

    /// WHY (#231 — Ukrainian as a fourth language, PR #862 review): «Правильно»
    /// is how a Ukrainian says "right", «Неправда» how the app asks a false
    /// statement to be answered. Both sit one letter from «неправильно»
    /// ("wrong" = record again) and re-recorded the answer. They must not
    /// count as "again" — and (#243.5) they change nothing.
    @Test("uk: «Правильно» / «Неправда» on the sheet are not 'again'", arguments: ["Правильно.", "Неправда."])
    func ukrainianNearWrongIsNotAgain(_ spoken: String) async {
        let (vm, silence, network) = makeVM(clock: TestClock())
        vm.settings.language = "uk"
        vm.currentSession = Fixtures.makeActiveSession(language: "uk")
        await openSheet(vm, silence, answer: "Київ")

        silence.simulateAnswerAudio(Data(count: 16000))
        silence.simulateCommandTranscript(spoken)
        // Not "again": the answer is NOT thrown away - it is confirmed as heard.
        await pumpUntil({ vm.quizState.isShowingResult }, "'\(spoken)' re-recorded the answer")
        #expect(vm.resultEvaluation?.userAnswer == "Київ")
        #expect(network.submitVoiceAnswerCallCount == 0)
    }

    // MARK: - The no-answer sheet

    /// WHY (car test): "potvrď" on the Again/Skip sheet SKIPPED the question.
    /// Skipping must be asked for ("next"), and the hint names that sheet's
    /// own words (#243.4: repeat, again, next — after the spoken offer).
    @Test("no-answer sheet: 'confirm' does nothing, 'next' skips, the hint names repeat/again/next")
    func noAnswerSheet() async {
        let clock = TestClock()
        let (vm, silence, network) = makeVM(clock: clock)
        vm.quizState = .processing
        vm.recordingCoordinator.handleTranscriptionFailure(allowAutoRetry: false)
        await pumpUntil({ !vm.recordingCoordinator.isSpeakingRetryPrompt }, "the offer line never ended")
        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.voiceCommandCoordinator.currentCommandScreen == .noAnswer)
        #expect(vm.commandListenerHint == VoiceCommandLexicon.hint(on: .noAnswer, language: .english))

        silence.simulateCommandTranscript("confirm")
        await drain()
        #expect(network.submitTextInputCallCount == 0, "a confirm skipped the question")
        #expect(vm.showAnswerConfirmation)

        silence.simulateCommandTranscript("next")
        await pumpUntil({ network.submitTextInputCallCount == 1 }, "'next' did not skip")
    }

    /// WHY (PR #199 review): pausing takes the mic down; resuming on the
    /// Again/Skip sheet must bring its "znova" / "ďalšia" listener back even
    /// though that sheet has no countdown to re-arm — otherwise the driver is
    /// left with a tap as the only way off it.
    @Test("resuming a paused no-answer sheet re-arms its command listener")
    func resumeNoAnswerSheetReArmsListener() async {
        let (vm, silence, network) = makeVM(clock: TestClock())
        vm.quizState = .processing
        vm.recordingCoordinator.handleTranscriptionFailure(allowAutoRetry: false)
        await pumpUntil({ !vm.recordingCoordinator.isSpeakingRetryPrompt }, "the offer line never ended")
        await vm.audioDeviceState.startSilenceDetectionListening()
        vm.enterPause()
        await pumpUntil({ vm.voiceCommandCoordinator.commandCapturePhase == .idle }, "pause kept the mic up")

        vm.exitPause()
        await pumpUntil({ vm.voiceCommandCoordinator.commandCapturePhase == .listening }, "resume never re-armed the listener")
        #expect(vm.voiceCommandCoordinator.currentCommandScreen == .noAnswer)
        #expect(vm.autoConfirmCountdown == 0, "the no-answer sheet still never counts down")

        silence.simulateCommandTranscript("next")
        await pumpUntil({ network.submitTextInputCallCount == 1 }, "'next' after resume did nothing")
    }
}
