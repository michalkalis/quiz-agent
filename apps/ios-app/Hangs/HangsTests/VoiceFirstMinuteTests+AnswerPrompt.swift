//
//  VoiceFirstMinuteTests+AnswerPrompt.swift
//  HangsTests
//
//  #263.9 (founder, car test 2026-12-14): "After the app says 'answer' it
//  must record at once; the start of the word was lost." The mic engine now
//  runs, held, under the "Answer." line, so only the route-tail guard stands
//  between the line's end and kept audio, and the go-tone plays when audio
//  starts being kept. The guard and a cold engine start both run on the test
//  clock here, so the measured gap is exact.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

extension VoiceFirstMinuteTests {
    /// The route-tail guard after the line (`AudioService.recordingSettle`)
    /// and what a cold engine start costs.
    static let routeGuard: Duration = .milliseconds(350)
    static let coldStart: Duration = .milliseconds(400)

    /// A question whose 10 s think window has just run out: the "Answer."
    /// line is playing or has played. `starts`: engine starts before it.
    private func rigAtAnswerLine(
        _ clock: TestClock<Duration>,
        commands: Bool = true,
        carRoute: Bool = false,
        holdLine: Bool = false,
        failingStart: Bool = false
    ) async -> (rig: Rig, starts: Int) {
        let rig = makeRig(clock: clock)
        rig.vm.settings.voiceCommandsEnabled = commands
        rig.silence.nextStartArmsVoiceProcessing = !carRoute
        // The policy's decision on this route, as the real engine reports it.
        rig.silence.voiceProcessingOnStart = carRoute
            ? VoiceProcessingStatus(mode: .offOutput, armed: false, outputPort: "BluetoothA2DPOutput")
            : VoiceProcessingStatus(mode: .on, armed: true, outputPort: "Speaker")
        rig.audio.prepareForRecordingGate = { try? await clock.sleep(for: Self.routeGuard) }
        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == 10 }, "the think window never started")
        if commands { await pumpUntil({ rig.silence.isListening }, "the think window's listener never came up") }
        rig.silence.onStartListeningSuspend = { try? await clock.sleep(for: Self.coldStart) }
        rig.silence.shouldFailSetup = failingStart
        rig.audio.holdsPlaybackUntilStopped = holdLine
        let starts = rig.silence.startListeningCallCount
        await clock.advance(by: .seconds(10)) // the window ends exactly here
        return (rig, starts)
    }

    private func micLiveCues(_ rig: Rig) -> Int {
        (rig.earcon.played + rig.earcon.hapticsOnly).count { $0 == .micLive }
    }

    private func answerCaptured(_ rig: Rig, _ clock: TestClock<Duration>) async throws -> AnswerCapturedReport {
        await advanceUntil(clock, limit: .seconds(Int(Config.autoRecordingDuration) + 5), { !rig.analytics.events(named: "answer_captured").isEmpty }, "the recording never ended")
        let event = try #require(rig.analytics.events(named: "answer_captured").first)
        guard case let .answerCaptured(report) = event else { throw CancellationError() }
        return report
    }

    /// WHY: the founder's drive (car, no voice processing). With the think
    /// window's engine kept up under the line, the answer is kept the moment
    /// the guard ends. On the old
    /// order (engine torn down for the line, cold start after the guard) the
    /// gap was guard + start: 750 ms here, and this test fails.
    @Test("after 'Answer.' the think window's engine records once the route guard has passed, the go-tone with it")
    func keptEngineRecordsAfterGuardOnly() async throws {
        let clock = TestClock()
        let (rig, starts) = await rigAtAnswerLine(clock, carRoute: true)
        await pumpUntil({ rig.audio.prepareForRecordingCallCount == 1 }, "the mic never began opening after the line")
        #expect(rig.silence.isListening && rig.silence.isHeldForPrompt, "the engine came down for the line, or ran unheld under it")

        await clock.advance(by: Self.routeGuard - .milliseconds(1))
        #expect(!rig.silence.isAnswerCaptureActive, "audio kept inside the route guard: the line's tail")
        #expect(micLiveCues(rig) == 0, "the go-tone played before anything was kept")

        await clock.advance(by: .milliseconds(1))
        await pumpUntil({ rig.silence.isAnswerCaptureActive }, "nothing kept once the guard passed")
        #expect(micLiveCues(rig) == 1, "the go-tone belongs to the moment audio starts being kept")
        #expect(!rig.silence.isHeldForPrompt)
        #expect(rig.silence.startListeningCallCount == starts, "an engine start sat between the line and the answer")
        #expect(rig.silence.answerDetectionStarts.last?.carriesNoiseFloor == true, "the answer recalibrates on itself")

        let report = try await answerCaptured(rig, clock)
        #expect(report.trigger == "auto")
        #expect(report.micWarm == true)
        #expect(report.promptToCaptureMs == 350, "line end → kept audio must be the route guard alone")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY (founder, drive 2026-12-14: the app's voice jumped in loudness): a
    /// voice-processing engine holds the session in `.voiceChat`, and a line
    /// played under it sounds at another loudness than the lines around it.
    /// On such a route the think window's engine comes down for "Answer."
    /// and the answer cold-starts after it, exactly as before #263.9.
    @Test("speaker route: 'Answer.' never plays while a voice-processing engine runs; the old order stays")
    func voiceProcessingEngineNeverUnderLine() async throws {
        let clock = TestClock()
        let (rig, starts) = await rigAtAnswerLine(clock, holdLine: true)
        #expect(starts > 0, "precondition: the think window's engine was up")
        await pumpUntil({ rig.audio.isPlaying }, "the answer line never played")
        #expect(!rig.silence.isListening && rig.silence.voiceProcessingStatus == nil, "the line plays under a voice-processing engine")
        #expect(!rig.silence.isHeldForPrompt)

        rig.audio.finishHeldClip()
        await pumpUntil({ rig.audio.prepareForRecordingCallCount == 1 }, "the mic never began opening after the line")
        await clock.advance(by: Self.routeGuard)
        await pumpUntil({ rig.silence.startListeningCallCount == starts + 1 }, "the answer never started its engine")
        await clock.advance(by: Self.coldStart)
        await pumpUntil({ rig.silence.isAnswerCaptureActive }, "nothing kept after the engine started")
        let report = try await answerCaptured(rig, clock)
        #expect(report.micWarm == false)
        #expect(report.promptToCaptureMs == 750, "the old order: guard, then the engine start")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: on the iPhone speaker a fresh engine arms voice processing, which
    /// switches the session to `.voiceChat` — mid-line that changes its volume.
    /// With nothing up (commands off) that route keeps the old order.
    @Test("speaker route with no engine up: nothing starts under the line, the engine starts after it")
    func voiceProcessingRouteKeepsOldOrder() async throws {
        let clock = TestClock()
        let (rig, starts) = await rigAtAnswerLine(clock, commands: false)
        await pumpUntil({ rig.audio.prepareForRecordingCallCount == 1 }, "the mic never began opening after the line")
        #expect(!rig.silence.isListening && rig.silence.startListeningCallCount == starts, "an engine started under the line")

        await clock.advance(by: Self.routeGuard)
        await pumpUntil({ rig.silence.startListeningCallCount == starts + 1 }, "the answer never started its engine")
        #expect(micLiveCues(rig) == 0, "the go-tone played while the engine was still starting")
        await clock.advance(by: Self.coldStart)
        await pumpUntil({ rig.silence.isAnswerCaptureActive }, "nothing kept after the engine started")
        #expect(micLiveCues(rig) == 1)

        let report = try await answerCaptured(rig, clock)
        #expect(report.micWarm == false)
        #expect(report.promptToCaptureMs == 750, "the cold order: guard, then the engine start")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: in the car (no voice processing) with nothing up, the engine
    /// starts under the line. Everything it hears there is the app's own
    /// voice: never kept, never uploaded (#119/#149); only what comes after
    /// the guard is the answer.
    @Test("car route with no engine up: the engine starts under the line, held; only audio after the guard is uploaded")
    func carRouteStartsEngineUnderLine() async throws {
        let clock = TestClock()
        let (rig, starts) = await rigAtAnswerLine(clock, commands: false, carRoute: true, holdLine: true)
        await pumpUntil({ rig.silence.startListeningCallCount == starts + 1 }, "no engine started under the line")
        await clock.advance(by: Self.coldStart)
        await pumpUntil({ rig.silence.isListening }, "the engine under the line never came up")
        #expect(rig.silence.isHeldForPrompt, "the engine under the line is not held")
        rig.silence.simulateAnswerAudio(Data(repeating: 0x7F, count: 32000)) // the line, through the mic
        #expect(!rig.silence.isAnswerCaptureActive && rig.vm.quizState == .askingQuestion)

        rig.audio.finishHeldClip()
        await pumpUntil({ rig.audio.prepareForRecordingCallCount == 1 }, "the mic never began opening after the line")
        await clock.advance(by: Self.routeGuard)
        await pumpUntil({ rig.silence.isAnswerCaptureActive }, "nothing kept once the guard passed")
        #expect(rig.silence.startListeningCallCount == starts + 1, "a second engine start after the line")
        rig.silence.simulateAnswerAudio(Data(repeating: 0x11, count: 9600)) // the answer
        await rig.vm.toggleRecording()
        await pumpUntil({ rig.network.submitVoiceAnswerCallCount == 1 }, "the answer was never uploaded")
        #expect(rig.network.capturedVoiceAnswerBytes == 9600 + 44, "the upload holds audio from under the line")

        let report = try #require(rig.analytics.events(named: "answer_captured").compactMap {
            if case let .answerCaptured(report) = $0 { report } else { nil }
        }.first)
        #expect(report.micWarm == true)
        #expect(report.promptToCaptureMs == 350)
        rig.vm.taskBag.cancelAll()
    }

    /// WHY (shared.md, beyond the happy path): a warm start that fails must
    /// not leave the player with a dead mic. The answer falls back to today's
    /// path, and from there to the plain recorder.
    @Test("an engine that fails to start under the line falls back: the answer still records")
    func failedWarmStartFallsBack() async {
        let clock = TestClock()
        let (rig, _) = await rigAtAnswerLine(clock, commands: false, carRoute: true, failingStart: true)
        await pumpUntil({ rig.audio.prepareForRecordingCallCount == 1 }, "the mic never began opening after the line")
        await clock.advance(by: Self.routeGuard)
        await pumpUntil({ rig.vm.quizState == .recording && rig.audio.isRecording }, "no recording after the failed warm start")
        #expect(micLiveCues(rig) == 1, "the player was never told to speak")
        #expect(!rig.silence.isHeldForPrompt)
        rig.vm.taskBag.cancelAll()
    }
}
