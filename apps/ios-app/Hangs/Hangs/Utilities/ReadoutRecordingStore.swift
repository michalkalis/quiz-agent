//
//  ReadoutRecordingStore.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8: read-out clips (`ReadoutCapture`)
//  wait under Documents/ReadoutRecordings as `<stamp>.wav` + `<stamp>.json`
//  until `AnswerRecordingUploader` sends them with `kind=readout`, so the
//  backend keeps them apart from answer recordings. The file handling
//  (complete pairs, delete after a 2xx) is `AnswerRecordingStore`'s, on this
//  folder; only the sidecar differs: it carries what the offline test needs
//  to line the mic up with what the app played.
//

import Foundation
import os

nonisolated enum ReadoutRecordingStore {
    static let folderName = "ReadoutRecordings"

    /// What the app was saying while the clip was recorded.
    enum ClipRole: String, Codable, Sendable {
        case question
        case result
        case explanation
    }

    /// One play request inside the clip (a failed question read plays twice).
    struct Playback: Codable, Sendable, Equatable {
        /// SHA-256 of the exact bytes handed to the player.
        var audioSha256: String
        var audioBytes: Int
        /// Host time the app asked the player to start (s).
        var requestedHostTimeSeconds: Double
        /// The same moment relative to the recording's first sample (ms);
        /// negative when the mic came up after the clip had started.
        var requestedOffsetMs: Int?
    }

    struct Sidecar: Codable, Sendable, Equatable {
        var kind = "readout"
        var recordedAt: Date
        var clipRole: ClipRole
        /// The clip's URL when it was downloaded (question, generic verdict).
        var clipURL: String?
        /// The text read, when the app knows it (question, explanation).
        var clipText: String?
        var playbacks: [Playback]
        var recordingStartHostTimeSeconds: Double?
        var sampleRate: Int
        var durationMs: Int
        /// Audio past the 60 s cap (or after a rate change), not kept.
        var droppedBytes: Int
        var inputPort: String
        var outputPort: String
        var voiceProcessing: Bool
        var voiceProcessingMode: String?
        var outputVolume: Float
        var outputLatencyMs: Int
        var inputLatencyMs: Int
        var language: String
        var sessionId: String?
        var questionId: String?
        var questionText: String?
        var options: [String: String]?
        var appVersion: String
        var build: String
    }

    static func directory(base: URL? = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first) -> URL? {
        base?.appendingPathComponent(folderName, isDirectory: true)
    }

    /// Save one clip; the stamp, or `nil` when the write failed (logged).
    @discardableResult
    static func save(wav: Data, sidecar: Sidecar, directory: URL?) -> String? {
        guard let directory else { return nil }
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            let stamp = AnswerRecordingStore.stamp(for: sidecar.recordedAt)
            try wav.write(to: directory.appendingPathComponent("\(stamp).wav"))
            try encoder.encode(sidecar).write(to: directory.appendingPathComponent("\(stamp).json"))
            return stamp
        } catch {
            Logger.audio.info("💾 Read-out clip not saved: \(error.localizedDescription, privacy: .public)")
            return nil
        }
    }

    static func sidecar(stamp: String, directory: URL) -> Sidecar? {
        guard let data = try? Data(contentsOf: directory.appendingPathComponent("\(stamp).json")) else { return nil }
        return try? decoder.decode(Sidecar.self, from: data)
    }

    private static let encoder: JSONEncoder = {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }()

    private static let decoder: JSONDecoder = {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }()
}
