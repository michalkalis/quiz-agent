//
//  RealRecordingReplayTests.swift
//  HangsTests
//
//  #262 (voice self-testing from beta recordings): replays the REAL consented
//  answer recordings (raw 16 kHz mono WAV + sidecar JSON, cached outside git by
//  scripts/voice_replay.py) through the real end-of-answer detector. Opt-in:
//  skipped unless TRUBBO_VOICE_SAMPLES_DIR points at the folder (xcodebuild:
//  pass it as TEST_RUNNER_TRUBBO_VOICE_SAMPLES_DIR). Per-clip results go to
//  TRUBBO_VOICE_REPLAY_OUT (a PRIVATE folder, never the repo); aggregate them
//  with scripts/voice_endpoint_aggregate.py.
//

import AVFoundation
import Foundation
@testable import Hangs
import Testing

@Suite("#262 real beta recordings — end-of-answer replay (opt-in, local)", .serialized)
@MainActor
struct RealRecordingReplayTests {
    private nonisolated static let env = ProcessInfo.processInfo.environment
    private nonisolated static let folder = env["TRUBBO_VOICE_SAMPLES_DIR"]

    /// WHY: synthetic road noise cannot say whether the detector behaves on
    /// what testers really recorded (route, voice processing, real rooms).
    @Test(
        "replay every recording: energy now, energy without the steady-noise rule, neural",
        .enabled(if: folder != nil, "skipped: no recordings folder")
    )
    func replayAll() async throws {
        let dir = URL(fileURLWithPath: try #require(Self.folder))
        let outDir = URL(fileURLWithPath: Self.env["TRUBBO_VOICE_REPLAY_OUT"] ?? dir.appendingPathComponent("replay").path)
        try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
        let vad = try await SileroVAD.loadBundled()
        var oldRule = EnergyVAD.Tuning()
        oldRule.steadySecs = 1e9 // the steady-noise release can never fire = pre-#1215

        let wavs = try FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "wav" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        var rows: [[String: Any]] = []
        for wav in wavs {
            let id = wav.deletingPathExtension().lastPathComponent
            let sidecarURL = wav.deletingPathExtension().appendingPathExtension("json")
            let sidecar = (try? Data(contentsOf: sidecarURL))
                .flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] } ?? [:]
            guard let samples = try? Self.load(wav), !samples.isEmpty else { continue }
            let now = await DetectorReplay.run(samples, neural: nil)
            let old = await DetectorReplay.run(samples, neural: nil, energyTuning: oldRule)
            let neural = await DetectorReplay.run(samples, neural: vad)
            var row: [String: Any] = [
                "id": id,
                "clipMs": Int((Double(samples.count) / SileroVAD.sampleRate * 1000).rounded()),
            ]
            for key in ["inputPort", "outputPort", "voiceProcessing", "firstSpeechMs", "lastSpeechEndMs", "durationMs", "language"] {
                if let value = sidecar[key] { row[key] = value }
            }
            row["energyNow"] = Self.encode(now)
            row["energyOldRule"] = Self.encode(old)
            row["neural"] = Self.encode(neural)
            rows.append(row)
        }
        let data = try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: outDir.appendingPathComponent("results.json"))
        #expect(!rows.isEmpty, "no readable recordings in \(dir.path)")
    }

    private static func encode(_ outcome: ReplayOutcome) -> [String: Any] {
        var out: [String: Any] = ["ranToEnd": outcome.stopSecs == nil]
        if let stop = outcome.stopSecs { out["stopMs"] = Int((stop * 1000).rounded()) }
        if let first = outcome.report.firstSpeechMs { out["firstSpeechMs"] = first }
        if let last = outcome.report.lastSpeechEndMs { out["lastSpeechEndMs"] = last }
        return out
    }

    private static func load(_ url: URL) throws -> [Float] {
        let file = try AVAudioFile(forReading: url, commonFormat: .pcmFormatFloat32, interleaved: false)
        guard file.processingFormat.sampleRate == SileroVAD.sampleRate,
              let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(file.length))
        else { throw CocoaError(.fileReadCorruptFile) }
        try file.read(into: buffer)
        guard let channel = buffer.floatChannelData?[0] else { throw CocoaError(.fileReadCorruptFile) }
        return Array(UnsafeBufferPointer(start: channel, count: Int(buffer.frameLength)))
    }
}
