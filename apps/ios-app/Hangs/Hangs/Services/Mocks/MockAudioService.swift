//
//  MockAudioService.swift
//  Hangs
//
//  Mock AudioService for DEBUG builds (SwiftUI previews, UI-test mode).
//

@preconcurrency import AVFoundation
import Combine
import Foundation
import os

#if DEBUG
    @MainActor
    final class MockAudioService: ObservableObject, AudioServiceProtocol {
        var isRecording = false
        var isPlaying = false
        var shouldFailRecording = false
        var shouldFailPlayback = false
        var mockRecordingData = Data("mock audio".utf8)
        /// Simulated playback length (real time, by design — see ios.md). Tests
        /// that only need "playback happened, then finished" set it to 0.
        var playbackDurationNs: UInt64 = 100_000_000

        // #67 Part A. Mirrors the real service's streaming-engine liveness so the
        // interruption teardown can be exercised headlessly. `startStreamingRecording`
        // marks it live; `stopStreamingRecording` clears it (like `audioEngine = nil`).
        private(set) var audioEngineActive = false

        /// Mirrors the real service's `isStreamingEngineActive` so the mutual
        /// single-engine guard (#109) is exercisable headlessly.
        var isStreamingEngineActive: Bool { audioEngineActive }

        var onInterruptionBegan: (@MainActor @Sendable () -> Void)?

        /// #185 track C. Set by the owner exactly like on the real service; a
        /// test fires it with the event the real decoder would produce.
        var onRouteChange: (@MainActor @Sendable (AudioRouteChange) -> Void)?

        /// #180 track G. When a center is given, the mock listens for the SAME
        /// `AVAudioSession.interruptionNotification` the real service does and runs
        /// it through the real decoder, so a test can post the notification iOS
        /// would post and watch the quiz state machine react. The block observer
        /// holds `self` weakly and dies with the test-private center.
        init(notificationCenter: NotificationCenter? = nil) {
            guard let notificationCenter else { return }
            _ = notificationCenter.addObserver(
                forName: AVAudioSession.interruptionNotification,
                object: nil,
                queue: .main
            ) { [weak self] notification in
                guard let phase = AudioService.interruptionPhase(from: notification) else { return }
                Task { @MainActor in
                    switch phase {
                    case .began:
                        self?.simulateInterruptionBegan()
                    case let .ended(shouldResume):
                        self?.simulateInterruptionEnded(options: shouldResume ? [.shouldResume] : [])
                    }
                }
            }
        }

        /// Drive a `.began` interruption through the SAME routing decision the real
        /// AudioService uses, so this mock can never drift from production behaviour.
        func simulateInterruptionBegan() {
            // A real interruption has the system deactivate the audio session
            // underneath the app — mirror that so `.ended` has something to recover.
            sessionActive = false
            switch AudioService.interruptionTeardown(
                isStreaming: audioEngineActive,
                isRecording: isRecording
            ) {
            case .streaming:
                stopStreamingRecording()
            case .batch:
                isRecording = false
            case .none:
                break
            }
            onInterruptionBegan?()
        }

        // #100.3. Mirrors whether the real AVAudioSession is active, so the
        // "mic doesn't recover after a call" regression is observable headlessly:
        // `startRecording`/`startStreamingRecording` fail while the session is
        // inactive, exactly like the real `engine.start()`/`record()` do.
        private(set) var sessionActive = true

        /// Drive a `.ended` interruption through the SAME decision the real
        /// AudioService uses, so this mock can never drift from production behaviour.
        func simulateInterruptionEnded(options: AVAudioSession.InterruptionOptions) {
            if AudioService.shouldResumeSession(options: options) {
                sessionActive = true
            }
        }

        // TTS spy (RS-11 / #59.1): the real audio stack is replaced by a no-op in
        // tests, so "was TTS actually attempted" is otherwise unobservable. Every
        // playOpusAudio call increments the count and records the last payload, even
        // when shouldFailPlayback throws (the attempt still happened).
        var playOpusCallCount = 0
        var lastPlayedData: Data?
        /// Every clip handed to `playOpusAudio`, in order.
        var playedData: [Data] = []

        /// Stop spy (tap-to-replay restart contract): proves an in-flight TTS was
        /// actually stopped before the restarted playback, which is otherwise
        /// unobservable with the no-op audio stack.
        var stopPlaybackCallCount = 0

        /// Fired once playback is IN FLIGHT (`isPlaying == true`), before the
        /// mock's duration sleep. Lets a test resume a racing task at a point where
        /// "the app is talking" is guaranteed to still hold, instead of betting on
        /// wall-clock ordering against that sleep — which is flaky under full-suite
        /// load. Not a spy: the call counts above cover observation.
        var onPlaybackStarted: (@MainActor () -> Void)?

        // Device management
        var availableInputDevices: [AudioDevice] = [.previewBuiltIn, .previewBluetooth]
        /// #200: headphones on the output route; empty = none connected.
        var bluetoothOutputDevices: [AudioDevice] = []
        var currentInputDevice: AudioDevice?
        var currentOutputDeviceName: String = "iPhone"

        /// Counts full quiz-session configurations (#136): pins that the ducking
        /// session is applied by the quiz-start path, never by Home arming.
        var setupAudioSessionCallCount = 0

        /// Fires as the quiz session is configured. Lets a test observe WHAT ELSE
        /// was true at that exact moment — #171 needs "the command listener was
        /// already down", which no call count can express after the fact.
        var onSetupAudioSession: (@MainActor () -> Void)?

        func setupAudioSession(mode _: AudioMode) throws {
            setupAudioSessionCallCount += 1
            onSetupAudioSession?()
        }

        /// Counts quiet Home-listening configurations (#136): pins that arming
        /// the command window on Home applies the mixable, non-ducking session.
        var setupQuietListeningSessionCallCount = 0

        /// Holds the quiet switch in flight until the test calls `releaseQuietSwitch()`.
        var holdsQuietSwitch = false
        private var heldQuietSwitch: CheckedContinuation<Void, Never>?

        func setupQuietListeningSession() async throws {
            setupQuietListeningSessionCallCount += 1
            guard holdsQuietSwitch else { return }
            await withCheckedContinuation { heldQuietSwitch = $0 }
        }

        func releaseQuietSwitch() {
            heldQuietSwitch?.resume()
            heldQuietSwitch = nil
        }

        var setupPlaybackOnlySessionCallCount = 0

        func setupPlaybackOnlySession() throws {
            setupPlaybackOnlySessionCallCount += 1
        }

        /// False mirrors launch with voice commands off (#237): the session is
        /// still the system default, which has no mic input, so the real
        /// engine reads a 0 Hz format and refuses to start.
        var hasRecordingSession = true
        var ensureRecordingSessionCallCount = 0

        func ensureRecordingSession() throws {
            ensureRecordingSessionCallCount += 1
            hasRecordingSession = true
        }

        /// Counts deactivations so the scene-phase teardown tests can assert the
        /// session is released only when idle (never under in-flight TTS).
        var deactivateSessionCallCount = 0

        func deactivateSession() {
            deactivateSessionCallCount += 1
        }

        /// #185 track C: counts session restores after a mic-engine teardown;
        /// the hook lets a test see what else was true at that moment (the
        /// voice-processing engine must already be gone).
        var restoreSessionCallCount = 0
        var onRestoreSession: (@MainActor () -> Void)?

        func restoreSessionAfterVoiceProcessing() {
            restoreSessionCallCount += 1
            onRestoreSession?()
        }

        func switchAudioMode(_: AudioMode) async throws {
            // Mock implementation
        }

        var micPermissionResult = true

        /// #188 G7: what the system currently reports; a request settles it.
        var micPermissionStatus: MicrophonePermissionStatus = .granted
        var micPermissionRequestCount = 0

        var microphonePermissionStatus: MicrophonePermissionStatus { micPermissionStatus }

        func requestMicrophonePermission() async -> Bool {
            micPermissionRequestCount += 1
            micPermissionStatus = micPermissionResult ? .granted : .denied
            return micPermissionResult
        }

        /// #174: a slow engine start, so tests can land a timer inside the gap
        /// between "recording asked for" and "mic actually open". #180 track A:
        /// the gap is a GATE the test releases, not a real-time sleep — the test
        /// fires the (clock-driven) cap inside it and then lets the handshake
        /// finish, so nothing races the wall clock under parallel load.
        var prepareForRecordingGate: (@MainActor () async -> Void)?

        /// Incremented as the handshake is entered, before the gate is awaited,
        /// so a test can pump until the engine start is genuinely in the gap.
        var prepareForRecordingCallCount = 0

        func prepareForRecording() async {
            isPlaying = false
            if isPlaybackPaused { releaseHeldClip(continuing: false) }
            prepareForRecordingCallCount += 1
            await prepareForRecordingGate?()
        }

        func startRecording() throws {
            if shouldFailRecording || !sessionActive {
                throw AudioError.recordingFailed
            }
            isRecording = true
        }

        func stopRecording() async throws -> Data {
            isRecording = false
            if shouldFailRecording {
                throw AudioError.recordingFailed
            }
            return mockRecordingData
        }

        func playOpusAudio(_ data: Data) async throws -> TimeInterval {
            playOpusCallCount += 1
            lastPlayedData = data
            playedData.append(data)
            if shouldFailPlayback {
                throw AudioError.playbackFailed
            }
            isPlaying = true
            onPlaybackStarted?()
            if holdsPlaybackUntilStopped {
                // A clip that never ends by itself: only `stopPlayback()` ends it
                // (CancellationError, as from the real service). No real-time wait.
                let continued = await withCheckedContinuation { stoppableClip = $0 }
                isPlaying = false
                guard continued else { throw CancellationError() }
                return 3.0
            }
            try await Task.sleep(nanoseconds: playbackDurationNs)
            if isPlaybackPaused {
                let continued = await withCheckedContinuation { heldClip = $0 }
                guard continued else { throw CancellationError() }
            }
            isPlaying = false
            return 3.0 // Mock duration
        }

        /// #200: a clip a pause is holding. `playOpusAudio` stays suspended in
        /// it until `resumePlayback()` continues it, or `stopPlayback()` ends
        /// it — its caller then gets `CancellationError`, as from the real service.
        /// A test that needs a clip still playing when the user acts: it stays
        /// in flight until `stopPlayback()`, with no timer to race.
        var holdsPlaybackUntilStopped = false
        private var stoppableClip: CheckedContinuation<Bool, Never>?

        /// #243.4: the held clip plays to its end (its caller returns normally).
        func finishHeldClip() {
            stoppableClip?.resume(returning: true)
            stoppableClip = nil
        }

        private(set) var isPlaybackPaused = false
        private var heldClip: CheckedContinuation<Bool, Never>?

        func pausePlayback() -> Bool {
            guard isPlaying else { return false }
            isPlaybackPaused = true
            return true
        }

        func resumePlayback() -> Bool {
            guard isPlaybackPaused else { return false }
            releaseHeldClip(continuing: true)
            return true
        }

        private func releaseHeldClip(continuing: Bool) {
            isPlaybackPaused = false
            heldClip?.resume(returning: continuing)
            heldClip = nil
        }

        func playOpusAudioFromBase64(_ base64: String) async throws -> TimeInterval {
            guard Data(base64Encoded: base64) != nil else {
                throw AudioError.invalidBase64
            }
            return try await playOpusAudio(Data())
        }

        func stopPlayback() async {
            stopPlaybackCallCount += 1
            isPlaying = false
            stoppableClip?.resume(returning: false)
            stoppableClip = nil
            if isPlaybackPaused { releaseHeldClip(continuing: false) }
        }

        /// The real service invokes this on an audio thread with each PCM chunk.
        /// The mock never runs a live engine, so it stores the handler and lets a
        /// test pump chunks through `emitStreamingChunk` — needed to exercise the
        /// #109 feedback WAV-tee headlessly.
        private(set) var streamingChunkHandler: PCMChunkHandler?

        func startStreamingRecording(onChunk: @escaping PCMChunkHandler) async throws {
            if shouldFailRecording || !sessionActive || !hasRecordingSession {
                throw AudioError.recordingFailed
            }
            // Single-engine invariant (#109): refuse a second concurrent start,
            // mirroring the real service's `guard audioEngine == nil`.
            if audioEngineActive {
                throw AudioError.recordingFailed
            }
            isRecording = true
            audioEngineActive = true
            streamingChunkHandler = onChunk
        }

        func stopStreamingRecording() {
            isRecording = false
            audioEngineActive = false
            streamingChunkHandler = nil
        }

        /// Test seam (#109): drive a PCM chunk through the streaming handler, as the
        /// real AVAudioEngine tap would, so the feedback WAV-tee can be verified.
        func emitStreamingChunk(_ data: Data) {
            streamingChunkHandler?(data)
        }

        /// #200: how often the app re-read the device lists from the session.
        private(set) var refreshAvailableDevicesCallCount = 0

        func refreshAvailableDevices() {
            // Mock: devices don't change on their own; a test edits the lists.
            refreshAvailableDevicesCallCount += 1
        }

        func setPreferredInputDevice(_ device: AudioDevice?) throws {
            currentInputDevice = device
        }
    }
#endif
