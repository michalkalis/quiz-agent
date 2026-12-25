//
//  EarconLoudnessTests.swift
//  HangsTests
//
//  TestFlight build 90 feedback (founder 2026-11-21): the volume jumped, the
//  mic-live tone sounded louder than the spoken questions. Measured offline:
//  at quarter scale the tone sat at about -17 LUFS while it sounds, as loud as
//  the questions (-16 to -17 LUFS integrated, all languages). The guard here
//  is the relationship the founder asked for, a subtle cue clearly under the
//  voice, measured against real question audio as the app receives it, not a
//  number on its own.
//
//  Founder 2026-12-14 (car test: "I don't know whether the app is processing"):
//  the signals must be clearly audible, a little quieter than the voice. The
//  gap moved from about 12 LU to about 5 LU for the mic-live tone; the command
//  tick stays perceptibly quieter (2-3 LU under the mic tone); the new "not
//  understood" buzz sits 2-3 LU under the tick (2026-12-14: 5 LU was not heard in the car).
//
//  Fixtures: one question clip per voice from production (en and sk George,
//  cs Josef), the backend's mastered MP3s unchanged (`Resources/speech_*.mp3`).
//

import Foundation
@testable import Hangs
import Testing

private final class LoudnessBundleToken {}

@Suite("Earcon loudness against speech")
struct EarconLoudnessTests {
    /// Founder 2026-12-14: the tones are "clearly audible, a little quieter than
    /// the voice", about 4 to 5 LU under it (before: 12). Never as loud as the
    /// voice (the 2026-11-21 complaint), never further than 7 LU under.
    static let minimumGapLU = 3.5
    static let maximumGapLU = 7.0

    nonisolated static let speechFixtures = ["speech_en_george", "speech_sk_george", "speech_cs_josef"]

    private func toneLoudness(_ earcon: Earcon = .micLive) -> Double {
        let data = EarconTone.wavData(for: earcon)
        let samples: [Float] = stride(from: 44, to: data.count, by: 2).map { offset in
            Float(Int16(bitPattern: UInt16(data[offset]) | UInt16(data[offset + 1]) << 8)) / Float(Int16.max)
        }
        return LoudnessMeter.whileSounding(samples, sampleRate: EarconTone.sampleRate)
    }

    private func speechLoudness(_ name: String) throws -> Double {
        let url = try #require(Bundle(for: LoudnessBundleToken.self).url(forResource: name, withExtension: "mp3"))
        let audio = try LoudnessMeter.read(url)
        return LoudnessMeter.integrated(audio.samples, sampleRate: audio.sampleRate)
    }

    /// WHY: a tone as loud as the question is the jump the founder heard on
    /// 2026-11-21; a tone 12 LU under it was missed in the car on 2026-12-14.
    /// Both signals the player waits for sit in between, whichever voice plays.
    @Test("The mic-live tone sits 3.5 to 7 LU under every voice; the tick a little further, up to 10",
          arguments: speechFixtures, [Earcon.micLive, .commandAck])
    func toneSitsJustUnderSpeech(_ fixture: String, _ earcon: Earcon) throws {
        let speech = try speechLoudness(fixture)
        // A clip that failed to decode would read as silence and pass
        // nothing; mastered speech lands near -16 LUFS.
        #expect((-24.0 ... -10.0).contains(speech), "\(fixture) measured \(speech) LUFS, not mastered speech")
        let tone = toneLoudness(earcon)
        #expect(tone <= speech - Self.minimumGapLU, "\(earcon) \(tone) LUFS too loud vs \(fixture) \(speech) LUFS")
        let maximum = earcon == .micLive ? Self.maximumGapLU : Self.maximumGapLU + 3
        #expect(tone >= speech - maximum, "\(earcon) \(tone) LUFS too quiet vs \(fixture) \(speech) LUFS")
    }

    /// WHY (founder 2026-12-14): the buzz says "heard you, no command" and
    /// must not disturb: clearly softer than the acknowledgement (about 6 LU),
    /// yet not so soft that road noise hides it.
    @Test("The not-understood buzz is 2-3 LU under the command tick and still audible")
    func buzzSitsUnderTick() throws {
        let gap = toneLoudness(.commandAck) - toneLoudness(.notUnderstood)
        #expect((2.0 ... 3.5).contains(gap), "buzz is \(gap) LU under the tick")
        for fixture in Self.speechFixtures {
            #expect(toneLoudness(.notUnderstood) > (try speechLoudness(fixture)) - 15, "the buzz would vanish under road noise")
        }
        let secs = EarconTone.segments(for: .notUnderstood).map(\.duration).reduce(0, +)
        #expect(secs > 0 && secs <= 0.15, "a short buzz, not a drone: \(secs) s")
        let fundamental = EarconTone.segments(for: .notUnderstood).first?.frequency ?? 0
        #expect((150.0 ... 180.0).contains(fundamental), "a low buzz, not a beep")
    }

    /// WHY (founder 2026-11-22, decision 4): a recognised command answers with
    /// one very short tick (2026-12-14: no longer quiet, see above). It confirms
    /// a word the player just said, so it stays a tick and does not overtake the
    /// mic tone (which asks them to start talking).
    @Test("The command tick is perceptibly quieter than, and much shorter than, the mic-live tone")
    func tickSitsUnderMicTone() {
        #expect(Earcon.commandAck.hasTone)
        // 2026-12-14: both now sit at the same audible gap; the tick must not overtake the tone that asks the player to talk.
        // Founder intent kept: the tick (an acknowledgement) is perceptibly quieter than the mic tone (the "go" cue), about 2-3 LU.
        let gap = toneLoudness(.micLive) - toneLoudness(.commandAck)
        #expect((1.5 ... 4.0).contains(gap), "the tick must sit about 2-3 LU under the mic tone, got \(gap)")
        let tickSecs = EarconTone.segments(for: .commandAck).map(\.duration).reduce(0, +)
        let micSecs = EarconTone.segments(for: .micLive).map(\.duration).reduce(0, +)
        #expect(tickSecs > 0 && tickSecs <= 0.05, "a tick, not a beep: \(tickSecs) s")
        #expect(tickSecs < micSecs / 2)
    }
}
