//
//  ReadoutCapture.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8: the raw mic while the app
//  reads aloud, for the offline test of voice commands said over the app's
//  own voice (docs/research/2026-12-15-voice-commands-during-playback.md,
//  "What to test first on recordings"). The listener tap tees its buffers
//  here before any conversion (`SilenceDetectionService.teeRaw`): native
//  rate, first channel, 16-bit. Appended on the audio thread, drained on the
//  main actor, capped at 60 s so a read that never ends cannot grow it.
//

import Foundation
import os

/// One tap buffer as the hardware delivered it.
nonisolated struct ReadoutAudioChunk: Sendable {
    var pcm16: Data
    var sampleRate: Double
    /// Host time of the buffer's first sample (s), when the tap knows it.
    var hostTimeSeconds: Double?
}

final nonisolated class ReadoutCapture: Sendable {
    static let maxSeconds = 60

    struct Snapshot: Sendable {
        var samples = Data()
        var sampleRate = 0
        /// Host time of the first kept sample (s): the recording's zero.
        var startHostTimeSeconds: Double?
        var droppedBytes = 0

        var durationMs: Int {
            sampleRate > 0 ? samples.count * 1000 / (sampleRate * MemoryLayout<Int16>.size) : 0
        }
    }

    private let state = OSAllocatedUnfairLock(initialState: Snapshot())

    /// The tap's sink. The first chunk fixes the rate; past 60 s, or after a
    /// rate change mid-clip (a route switch), the rest is dropped and counted.
    func append(_ chunk: ReadoutAudioChunk) {
        state.withLock { current in
            let rate = Int(chunk.sampleRate)
            if current.sampleRate == 0 {
                current.sampleRate = rate
                current.startHostTimeSeconds = chunk.hostTimeSeconds
            }
            let maxBytes = Self.maxSeconds * current.sampleRate * MemoryLayout<Int16>.size
            guard rate == current.sampleRate, current.samples.count + chunk.pcm16.count <= maxBytes else {
                current.droppedBytes += chunk.pcm16.count
                return
            }
            current.samples.append(chunk.pcm16)
        }
    }

    /// Everything kept so far; the capture is empty afterwards.
    func finish() -> Snapshot {
        state.withLock { current in
            let taken = current
            current = Snapshot()
            return taken
        }
    }
}
