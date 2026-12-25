//
//  PromptHoldVADTests.swift
//  HangsTests
//
//  #263.9 (car test 2026-12-14): the mic engine held under the "Answer."
//  line, the noise floor carried into the answer, and the go-tone kept but
//  not judged. Same rig as SilenceDetectionVADTests: a `TestClock` advanced
//  20 ms per tap buffer.
//

import AVFoundation
import Clocks
import Foundation
@testable import Hangs
import os
import Speech
import Testing

@MainActor
private final class EventBox {
    var events: [SilenceEvent] = []
    var starts: Int { events.filter { $0 == .speechStarted }.count }
}

@MainActor
private func record(_ service: SilenceDetectionService) -> EventBox {
    let box = EventBox()
    let stream = service.makeSilenceEventStream()
    Task { for await event in stream { box.events.append(event) } }
    return box
}

/// `seconds` of 20 ms buffers at `db`, the clock following audio time.
@MainActor
private func feed(_ service: SilenceDetectionService, _ clock: TestClock<Duration>, db: Float, seconds: Double) async {
    for _ in 0 ..< Int((seconds / 0.02).rounded()) {
        service.handleInputLevel(InputLevelSample(db: db, duration: 0.02))
        await clock.advance(by: .milliseconds(20))
    }
}

private let noiseDb: Float = -50
private let voiceDb: Float = -35

@Suite("#263.9 engine held under the answer line — floor, go-tone, transcriber gate")
@MainActor
struct PromptHoldVADTests {
    private func makeService() -> (SilenceDetectionService, TestClock<Duration>) {
        let clock = TestClock()
        return (SilenceDetectionService(clock: AnyClock(clock)), clock)
    }

    /// WHY (car test 2026-12-14): the driver answers the moment "Answer."
    /// ends. The prompt itself must raise no edge and leave the cabin floor
    /// alone, and an answer begun 40 ms after the sink opens must be heard —
    /// not calibrated into the floor, as the fresh-calibration start did.
    @Test("held under the prompt nothing is judged; an answer at once is heard on the carried floor")
    func heldPromptThenImmediateAnswer() async throws {
        let (service, clock) = makeService()
        let box = record(service)
        await feed(service, clock, db: noiseDb, seconds: 0.6) // think window: cabin only

        service.holdCaptureForPrompt(true)
        #expect(service.isHeldForPrompt)
        await feed(service, clock, db: -20, seconds: 0.8) // "Answer." out of the car speakers
        #expect(box.starts == 0, "the app's own line was taken for speech")

        service.holdCaptureForPrompt(false)
        service.beginAnswerDetection(minSpeechDuration: VADTuning.minSpeechDurationSecs, carriesNoiseFloor: true, ignoredLeadSecs: 0)
        await feed(service, clock, db: noiseDb, seconds: 0.04)
        await feed(service, clock, db: voiceDb, seconds: 0.4)
        await pumpUntil({ box.starts == 1 }, "the answer begun at once was swallowed")
        let report = service.endAnswerDetection()
        let firstSpeechMs = try #require(report.firstSpeechMs)
        #expect(firstSpeechMs <= 120, "speech reported \(firstSpeechMs) ms in, after a 40 ms start")

        // The old start (fresh calibration) on the same audio hears nothing.
        let (fresh, freshClock) = makeService()
        let freshBox = record(fresh)
        fresh.beginAnswerDetection(minSpeechDuration: VADTuning.minSpeechDurationSecs)
        await feed(fresh, freshClock, db: noiseDb, seconds: 0.04)
        await feed(fresh, freshClock, db: voiceDb, seconds: 0.4)
        for _ in 0 ..< 20 {
            await Task.yield()
        }
        #expect(freshBox.starts == 0, "calibrating on the answer now hears it; this test no longer guards the carried floor")
    }

    /// WHY: the go-tone now plays when the answer starts being kept, so it
    /// is in the recording. Taken for speech, a 140 ms tone passes the MCQ
    /// blip bar and an empty answer is submitted; the lead keeps it unjudged.
    @Test("the go-tone at the start of the answer is kept but never taken for speech")
    func goToneIsNotSpeech() async {
        let lead = VADTuning.goToneLeadSecs(outputLatency: 0.02)
        for (ignored, expectedStarts) in [(lead, 0), (0, 1)] {
            let (service, clock) = makeService()
            let box = record(service)
            await feed(service, clock, db: noiseDb, seconds: 0.6)
            service.beginAnswerDetection(minSpeechDuration: VADTuning.mcqMinSpeechDurationSecs, carriesNoiseFloor: true, ignoredLeadSecs: ignored)
            await feed(service, clock, db: noiseDb, seconds: 0.02) // the route's latency
            await feed(service, clock, db: -38, seconds: VADTuning.goToneSecs)
            await feed(service, clock, db: noiseDb, seconds: 1.2)
            for _ in 0 ..< 20 {
                await Task.yield()
            }
            #expect(box.starts == expectedStarts, "lead \(ignored) s: \(box.starts) speech starts")
            let report = service.endAnswerDetection()
            #expect(report.levelBuffers == 68, "every buffer, the tone's too, belongs to the recording")
        }
    }

    /// WHY (#119/#149): under the prompt the tap keeps running. Its buffers
    /// must not reach the command transcriber, or the app transcribes its own
    /// "Answer." and can fire the "answer" command on itself.
    @Test("held, the tap hands the command transcriber nothing; released, it does; a stop ends the hold")
    func heldTapFeedsNoTranscriber() async throws {
        let format = try #require(AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: false))
        let buffer = try #require(AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 160))
        buffer.frameLength = 160
        let (stream, continuation) = AsyncStream<AnalyzerInput>.makeStream()
        let hold = OSAllocatedUnfairLock(initialState: true)
        SilenceDetectionService.forward(buffer, to: continuation, unless: hold)
        hold.withLock { $0 = false }
        SilenceDetectionService.forward(buffer, to: continuation, unless: hold)
        continuation.finish()
        var forwarded = 0
        for await _ in stream {
            forwarded += 1
        }
        #expect(forwarded == 1, "\(forwarded) buffers reached the transcriber; only the released one may")

        let (service, _) = makeService()
        service.holdCaptureForPrompt(true)
        service.stopListening()
        #expect(!service.isHeldForPrompt, "a hold outlived its engine")
    }

    /// WHY: the tone lead is sized from the tone the player actually hears.
    @Test("the go-tone lead covers the mic-live tone, the route's latency and a margin")
    func goToneLeadMatchesTheTone() {
        let tone = EarconTone.segments(for: .micLive).reduce(0) { $0 + $1.duration }
        #expect(abs(VADTuning.goToneSecs - tone) < 1e-9)
        #expect(abs(VADTuning.goToneLeadSecs(outputLatency: 0.2) - (tone + 0.2 + VADTuning.goToneMarginSecs)) < 1e-9)
    }
}
