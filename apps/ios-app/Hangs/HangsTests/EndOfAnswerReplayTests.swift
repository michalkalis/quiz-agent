//
//  EndOfAnswerReplayTests.swift
//  HangsTests
//
//  #260 (tester feedback 2026-12-13, "recording does not end by itself"):
//  the energy detector calibrates its noise floor in the first 0.3 s and
//  froze it while speech was active, so noise that rose after that kept the
//  answer "speaking" until the 8 s cap (`answer_captured` 2026-10..12: 16 % of
//  energy-detector answers ran to the cap, most still "speaking" at the end).
//  Each case replays a spoken answer over road noise through the real answer
//  detector (RoadNoiseReplay.swift) with the energy detector deciding.
//

import Foundation
@testable import Hangs
import Testing

@Suite("#260 end of the answer — the energy detector under noise", .serialized)
@MainActor
struct EndOfAnswerReplayTests {
    /// What the player waits after the last word before the answer is sent.
    private static let promptStopSecs = 1.0

    /// WHY: the bug itself. A truck or a rough stretch makes the road louder
    /// while the player answers; the floor measured before is now too low and
    /// the steady noise read as speech until the cap. The answer must be sent
    /// about a second after the last word.
    @Test("noise that rose during the answer: the recording ends within ~1 s of the last word")
    func noiseRoseDuringAnswer() async throws {
        let cabin = try CabinAnswer(speech: ReplayFixture.speech("vad_answer_sk"), swellDb: 10, swellFromSecs: 1.5)
        let outcome = await DetectorReplay.run(cabin.mix(), neural: nil)

        #expect(outcome.report.detector == .energy)
        let stop = try #require(outcome.stopSecs, "ran to the cap: \(outcome.report)")
        #expect(stop > cabin.speechEndSecs, "stopped at \(stop) s, before the answer ended at \(cabin.speechEndSecs) s")
        #expect(stop <= cabin.speechEndSecs + Self.promptStopSecs, "stopped \(stop - cabin.speechEndSecs) s after the last word")
        let lastSpeechEnd = try #require(outcome.report.lastSpeechEndMs)
        #expect(
            Double(lastSpeechEnd) / 1000 <= cabin.speechEndSecs + 0.2,
            "the report must date the end of speech to the last word, not to when the noise was recognised"
        )
    }

    /// WHY: loud noise from the first moment is the floor the detector
    /// measures; a short answer on top must still end promptly.
    @Test("steady loud noise from the start: a short answer ends within ~1 s")
    func loudSteadyNoise() async throws {
        let cabin = try CabinAnswer(speech: ReplayFixture.speech("vad_answer_en"), noiseDb: -32)
        let outcome = await DetectorReplay.run(cabin.mix(), neural: nil)

        let onset = try #require(outcome.firstSpeechSecs, "no speech heard: \(outcome.report)")
        #expect(onset >= cabin.leadInSecs && onset < cabin.leadInSecs + 0.5, "onset at \(onset) s")
        let stop = try #require(outcome.stopSecs, "ran to the cap: \(outcome.report)")
        #expect(stop > cabin.speechEndSecs && stop <= cabin.speechEndSecs + Self.promptStopSecs, "stopped at \(stop) s")
    }

    /// WHY: the quiet case must keep its 0.8 s hangover — no slower than today.
    @Test("quiet room: the answer ends 0.8 s after the last word")
    func quietRoom() async throws {
        let cabin = try CabinAnswer(speech: ReplayFixture.speech("vad_answer_en"), noiseDb: -70)
        let outcome = await DetectorReplay.run(cabin.mix(), neural: nil)

        let stop = try #require(outcome.stopSecs, "ran to the cap: \(outcome.report)")
        // One 20 ms buffer of slack: the replay sees the stop at a buffer end.
        #expect(
            stop > cabin.speechEndSecs && stop <= cabin.speechEndSecs + VADTuning.silenceHangoverSecs + 0.02,
            "stopped \(stop - cabin.speechEndSecs) s after the last word"
        )
    }

    /// WHY: "Leonardo … da Vinci" — a natural pause inside the answer must not
    /// send the first half, on a steady road and with the louder road too
    /// (there the pause itself is a steady stretch of noise).
    @Test("a 0.5 s pause inside the answer does not cut it", arguments: [Float(0), 10])
    func pauseInsideAnswer(swellDb: Float) async throws {
        let pause = [Float](repeating: 0, count: Int(0.5 * SileroVAD.sampleRate))
        let speech = try ReplayFixture.speech("vad_answer_sk") + pause + ReplayFixture.speech("vad_answer_en")
        let cabin = CabinAnswer(speech: speech, swellDb: swellDb, swellFromSecs: 1.5)
        let outcome = await DetectorReplay.run(cabin.mix(), neural: nil)

        let stop = try #require(outcome.stopSecs, "ran to the cap: \(outcome.report)")
        #expect(stop > cabin.speechEndSecs, "the answer was cut at \(stop) s; it ends at \(cabin.speechEndSecs) s")
        #expect(stop <= cabin.speechEndSecs + Self.promptStopSecs, "stopped \(stop - cabin.speechEndSecs) s after the last word")
    }

    /// WHY: road noise that grows slowly (speeding up on a motorway) is noise,
    /// not an answer: the floor follows it and nothing is sent.
    @Test("slowly rising noise without speech is not an answer")
    func slowlyRisingNoise() async {
        let cabin = CabinAnswer(speech: [], swellDb: 12, swellFromSecs: 1.0, swellRampSecs: 6)
        let outcome = await DetectorReplay.run(cabin.mix(), neural: nil)

        #expect(outcome.stopSecs == nil, "noise was sent as an answer at \(outcome.stopSecs ?? -1) s")
        #expect(!outcome.report.energyHeardSpeech, "rising noise read as speech: \(outcome.report)")
    }
}
