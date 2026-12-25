//
//  ReadoutRecorder.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8 (diagnostic, TestFlight/Debug
//  only): while the app reads the question, the result or the explanation
//  aloud on a route without voice processing, the raw mic is kept and sent
//  with what was playing, so voice commands over the app's own voice can be
//  measured offline on car recordings before any barge-in is built
//  (docs/research/2026-12-15-voice-commands-during-playback.md). Nothing is
//  recognised or acted on. The engine side (hold, start, release) lives in
//  `AudioDeviceState+Readout`; this object owns one clip's capture and what
//  happens to it afterwards. With the switch off it creates nothing.
//

import AVFoundation
import CryptoKit
import Foundation

/// What the app is about to read aloud.
struct ReadoutClip: Equatable {
    var role: ReadoutRecordingStore.ClipRole
    var url: String?
    var text: String?
}

/// The quiz context a clip is filed under.
struct ReadoutContext {
    var language: String
    var sessionId: String?
    var questionId: String?
    var questionText: String?
    var options: [String: String]?
}

/// Where the sound and the mic were while the clip played.
struct ReadoutRoute: Equatable {
    var inputPort: String
    var outputPort: String
    var outputVolume: Float
    var outputLatencyMs: Int
    var inputLatencyMs: Int

    static func current() -> ReadoutRoute {
        let session = AVAudioSession.sharedInstance()
        return ReadoutRoute(
            inputPort: VoiceProcessingPolicy.currentInputPort(),
            outputPort: VoiceProcessingPolicy.currentOutputPort(),
            outputVolume: session.outputVolume,
            outputLatencyMs: Int((session.outputLatency * 1000).rounded()),
            inputLatencyMs: Int((session.inputLatency * 1000).rounded())
        )
    }
}

@MainActor
final class ReadoutRecorder {
    private struct Recording {
        let clip: ReadoutClip
        let capture: ReadoutCapture
        let recordedAt: Date
        var playbacks: [(sha256: String, bytes: Int, hostTimeSeconds: Double)] = []
    }

    let isEnabled: @MainActor () -> Bool
    private let directory: URL?
    private let uploader: AnswerRecordingUploading?
    private let context: @MainActor () -> ReadoutContext
    private let route: @MainActor () -> ReadoutRoute
    private let hostTimeSeconds: @MainActor () -> Double
    private let now: @MainActor () -> Date
    private var recording: Recording?
    /// Captures ever created: the flag-off test proves this stays 0.
    private(set) var capturesCreated = 0

    init(
        isEnabled: @escaping @MainActor () -> Bool = { VoicePipelineFlags.recordDuringReadout },
        directory: URL? = ReadoutRecordingStore.directory(),
        uploader: AnswerRecordingUploading?,
        context: @escaping @MainActor () -> ReadoutContext,
        route: @escaping @MainActor () -> ReadoutRoute = ReadoutRoute.current,
        hostTimeSeconds: @escaping @MainActor () -> Double = { AVAudioTime.seconds(forHostTime: mach_absolute_time()) },
        now: @escaping @MainActor () -> Date = { .now }
    ) {
        self.isEnabled = isEnabled
        self.directory = directory
        self.uploader = uploader
        self.context = context
        self.route = route
        self.hostTimeSeconds = hostTimeSeconds
        self.now = now
    }

    var isRecording: Bool { recording != nil }

    /// Start keeping the tap's raw buffers for `clip`.
    func begin(_ clip: ReadoutClip, on service: SilenceDetectionServiceProtocol) {
        let capture = ReadoutCapture()
        capturesCreated += 1
        recording = Recording(clip: clip, capture: capture, recordedAt: now())
        service.setReadoutAudioSink { capture.append($0) }
    }

    /// The exact bytes are about to be handed to the player.
    func notePlayback(_ audio: Data) {
        guard recording != nil else { return }
        let digest = SHA256.hash(data: audio).map { String(format: "%02x", $0) }.joined()
        recording?.playbacks.append((digest, audio.count, hostTimeSeconds()))
    }

    /// The clip is over: stop the tee, file what was kept, kick the upload.
    func finish(on service: SilenceDetectionServiceProtocol) {
        guard let recording else { return }
        self.recording = nil
        service.setReadoutAudioSink(nil)
        let snapshot = recording.capture.finish()
        // Diagnostic only: a clip with no audio (the engine never came up
        // before the read ended) or one that cannot be written is dropped
        // without a word. The player must never notice this recorder, and a
        // lost clip only means one sample fewer for the offline test.
        guard !snapshot.samples.isEmpty else { return }
        let sidecar = makeSidecar(recording, snapshot, status: service.voiceProcessingStatus)
        let wav = WAVEncoder.wav(pcm16: snapshot.samples, sampleRate: snapshot.sampleRate)
        guard ReadoutRecordingStore.save(wav: wav, sidecar: sidecar, directory: directory) != nil else { return }
        uploader?.requestUpload()
    }

    private func makeSidecar(
        _ recording: Recording,
        _ snapshot: ReadoutCapture.Snapshot,
        status: VoiceProcessingStatus?
    ) -> ReadoutRecordingStore.Sidecar {
        let context = context()
        let route = route()
        let info = Bundle.main.infoDictionary
        return ReadoutRecordingStore.Sidecar(
            recordedAt: recording.recordedAt,
            clipRole: recording.clip.role,
            clipURL: recording.clip.url,
            clipText: recording.clip.text,
            playbacks: recording.playbacks.map { playback in
                ReadoutRecordingStore.Playback(
                    audioSha256: playback.sha256,
                    audioBytes: playback.bytes,
                    requestedHostTimeSeconds: playback.hostTimeSeconds,
                    requestedOffsetMs: snapshot.startHostTimeSeconds.map {
                        Int(((playback.hostTimeSeconds - $0) * 1000).rounded())
                    }
                )
            },
            recordingStartHostTimeSeconds: snapshot.startHostTimeSeconds,
            sampleRate: snapshot.sampleRate,
            durationMs: snapshot.durationMs,
            droppedBytes: snapshot.droppedBytes,
            inputPort: route.inputPort,
            outputPort: route.outputPort,
            voiceProcessing: status?.armed ?? false,
            voiceProcessingMode: status?.mode.rawValue,
            outputVolume: route.outputVolume,
            outputLatencyMs: route.outputLatencyMs,
            inputLatencyMs: route.inputLatencyMs,
            language: context.language,
            sessionId: context.sessionId,
            questionId: context.questionId,
            questionText: context.questionText,
            options: context.options,
            appVersion: info?["CFBundleShortVersionString"] as? String ?? "",
            build: info?["CFBundleVersion"] as? String ?? ""
        )
    }
}
