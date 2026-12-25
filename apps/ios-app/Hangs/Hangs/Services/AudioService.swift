//
//  AudioService.swift
//  Hangs
//
//  Audio recording and playback service
//  @MainActor because AVFoundation requires main thread
//
//  IMPORTANT: Audio Format Compatibility
//  - iOS AVPlayer supports Opus ONLY in CAF/MOV/MP4 containers
//  - OggOpus (.opus/.ogg) is NOT supported by AVPlayer
//  - Backend must serve MP3 or AAC in M4A for reliable playback
//  - See: https://developer.apple.com/documentation/avfoundation/avasset
//

// @preconcurrency: AVAudioNodeTapBlock / AVAudioConverterInputBlock are not
// `@Sendable`-annotated in AVFoundation. Without this, Swift 6 strict concurrency
// infers @MainActor isolation for closures passed to `installTap`/`converter.convert`
// in a @MainActor class, and the runtime isolation check fires
// `dispatch_assert_queue(main)` when AVAudio invokes the tap on an audio thread →
// crash. See Sentry CARQUIZ-1 + Swift migration guide "Handle Unmarked Sendable Closures".
@preconcurrency import AVFoundation
import AVKit
import Combine
import Foundation
import os
import Sentry
import UIKit

/// Callback for streaming PCM audio chunks (raw 16kHz 16-bit mono PCM data)
typealias PCMChunkHandler = @Sendable (Data) -> Void

/// Protocol for audio operations
@MainActor
protocol AudioServiceProtocol: AnyObject, Sendable {
    var isRecording: Bool { get }
    var isPlaying: Bool { get }

    /// True while a streaming PCM engine (`AVAudioEngine`) is live. The feedback
    /// dictation sheet and the quiz share ONE engine, so this is the mutual
    /// single-engine guard (#64/#77/#109): the quiz refuses to start recording while
    /// the feedback sheet is dictating, and vice-versa.
    var isStreamingEngineActive: Bool { get }

    /// Invoked on the main actor when an audio-session interruption (`.began` —
    /// e.g. an incoming phone call) tears down an active *streaming* recording.
    /// The owner (QuizViewModel) uses it to leave `.recording` and reset streaming
    /// STT so no recording is stranded after the call (#67 Part A).
    var onInterruptionBegan: (@MainActor @Sendable () -> Void)? { get set }

    /// #185 track C: invoked on the main actor for every audio route change
    /// with the decoded event. The owner (QuizViewModel → AudioDeviceState)
    /// re-evaluates the live command listener's voice processing against it.
    var onRouteChange: (@MainActor @Sendable (AudioRouteChange) -> Void)? { get set }

    // Device management
    var availableInputDevices: [AudioDevice] { get }
    /// #200: Bluetooth headphones/headsets on the current OUTPUT route (A2DP or
    /// LE). iOS offers their microphone as an input only while the session
    /// allows Bluetooth HFP (call mode), so in Media Mode they are absent from
    /// `availableInputDevices` even though they are connected. Defaults to none.
    var bluetoothOutputDevices: [AudioDevice] { get }
    var currentInputDevice: AudioDevice? { get }
    var currentOutputDeviceName: String { get }

    func setupAudioSession(mode: AudioMode) throws
    /// Suspends (never blocks the main thread) until the switch is done, so a
    /// caller can start its listener after it (Sentry CARQUIZ-X).
    func setupQuietListeningSession() async throws
    /// #230.2: a guest's phone only plays the question. No microphone, mixable,
    /// so it never interrupts a call or music that is already running.
    func setupPlaybackOnlySession() throws
    /// Text dictation outside a quiz: make sure the session can record.
    /// With voice commands off (#237) nothing else sets one up on Home.
    func ensureRecordingSession() throws
    func deactivateSession()
    /// #185 track C: undo the implicit `.voiceChat` a voice-processing engine
    /// leaves on the session — called while no command-listener engine is up
    /// (right after its teardown, before anything plays, and before a fresh
    /// start asks the policy). No-op when nothing drifted.
    func restoreSessionAfterVoiceProcessing()
    func switchAudioMode(_ mode: AudioMode) async throws
    /// #188 G7: where the system stands on microphone access right now, so a
    /// caller can ask only while it is still undetermined.
    var microphonePermissionStatus: MicrophonePermissionStatus { get }
    func requestMicrophonePermission() async -> Bool
    func prepareForRecording() async // Stops playback and waits for hardware settle
    func startRecording() throws
    func stopRecording() async throws -> Data
    func playOpusAudio(_ data: Data) async throws -> TimeInterval
    func playOpusAudioFromBase64(_ base64: String) async throws -> TimeInterval
    func stopPlayback() async // Now async for proper cleanup
    /// #200: hold the clip that is playing where it is — its caller stays
    /// suspended in `playOpusAudio` — so `resumePlayback()` continues the SAME
    /// clip. `false` when nothing is playing. `stopPlayback()` still ends a
    /// held clip (its caller gets `CancellationError`).
    func pausePlayback() -> Bool
    /// #200: continue the clip `pausePlayback()` held. `false` when there is
    /// none any more (stopped, superseded, interrupted) — the caller decides
    /// what to play instead.
    func resumePlayback() -> Bool

    // Streaming PCM recording (for ElevenLabs STT)
    func startStreamingRecording(onChunk: @escaping PCMChunkHandler) async throws
    func stopStreamingRecording()

    // Device selection
    func refreshAvailableDevices()
    func setPreferredInputDevice(_ device: AudioDevice?) throws
}

extension AudioServiceProtocol {
    var bluetoothOutputDevices: [AudioDevice] { [] }
}

/// Main actor audio service for AVFoundation operations
@MainActor
final class AudioService: NSObject, ObservableObject, AudioServiceProtocol {
    @Published private(set) var isRecording = false
    @Published private(set) var isPlaying = false

    /// See `AudioServiceProtocol.onInterruptionBegan`. Set by the owner (QuizViewModel).
    var onInterruptionBegan: (@MainActor @Sendable () -> Void)?

    /// See `AudioServiceProtocol.onRouteChange`. Set by the owner (QuizViewModel).
    var onRouteChange: (@MainActor @Sendable (AudioRouteChange) -> Void)?

    /// Where the session observers register. Injected so a unit test can post the
    /// `AVAudioSession` notifications iOS posts through a private center and watch
    /// this service react — no live audio session, no real phone call (#180 track G).
    private let notificationCenter: NotificationCenter

    /// Where session switches run, in order, off the main thread (CARQUIZ-X).
    let sessionQueue: AudioSessionQueue

    init(
        notificationCenter: NotificationCenter = .default,
        sessionSwitcher: any AudioSessionSwitching = SystemAudioSessionSwitcher()
    ) {
        self.notificationCenter = notificationCenter
        sessionQueue = AudioSessionQueue(switcher: sessionSwitcher)
        super.init()
    }

    // MARK: - Device Management

    /// Available input devices (microphones)
    @Published private(set) var availableInputDevices: [AudioDevice] = []

    /// Bluetooth headphones/headsets on the output route (see the protocol).
    @Published private(set) var bluetoothOutputDevices: [AudioDevice] = []

    /// Currently active input device (nil = automatic)
    @Published private(set) var currentInputDevice: AudioDevice?

    /// Current output device name for display
    var currentOutputDeviceName: String {
        let session = AVAudioSession.sharedInstance()
        if let output = session.currentRoute.outputs.first {
            return output.portName
        }
        return "iPhone"
    }

    // MARK: - Playback State

    /// Consolidated playback state - single source of truth
    /// Replaces the previous triple-variable tracking (currentPlaybackTask, currentPlaybackId, isPlaybackComplete)
    enum PlaybackState: Equatable, Sendable {
        case idle
        case playing(id: UUID)

        var isIdle: Bool {
            if case .idle = self { return true }
            return false
        }

        var playbackId: UUID? {
            if case let .playing(id) = self { return id }
            return nil
        }
    }

    /// `private(set)` so the operation-overlap contract is assertable without a
    /// live AVPlayer — same test-seam rationale as `streamingGeneration`.
    private(set) var playbackState: PlaybackState = .idle

    // Stream continuation for the active playback operation, PAIRED with the id it
    // belongs to. The pairing is the point (#133 V12): every late caller — the stall
    // timer, a body unwinding after it was superseded, `cleanupPlayback` — must act
    // on ITS OWN operation, not on whatever happens to be playing now.
    // AsyncThrowingStream.Continuation.finish() is safe to call multiple times (subsequent calls are no-ops),
    // eliminating the double-resume crashes that CheckedContinuation caused.
    private var playbackStreamContinuation: (id: UUID, continuation: AsyncThrowingStream<TimeInterval, Error>.Continuation)?

    /// #200: the current clip is held by a quiz pause (`pausePlayback`). It
    /// belongs to the current operation only — every new operation starts
    /// unheld, so a stale hold can never silence the next clip.
    private(set) var isPlaybackPaused = false

    private var audioRecorder: AVAudioRecorder?
    private var audioPlayer: AVPlayer?
    private var currentAudioMode: AudioMode = .default

    /// The configuration the session was last set up with (quiz or quiet Home)
    /// — what `restoreSessionAfterVoiceProcessing` puts back (#185 track C).
    /// Internal setter: the #204.4 route reconcile (AudioService+MicCapture)
    /// moves it between `.spokenAudio` and `.default`.
    var appliedSessionConfiguration: SessionConfiguration?

    /// Whether the session is active as far as this service knows: set by the
    /// quiet switch, cleared by a deactivation or an interruption. With
    /// `appliedSessionConfiguration` it tells a quiet switch that changes
    /// nothing apart from one that must run (CARQUIZ-X).
    private(set) var isSessionActive = false

    /// #204.4 / #204.5: what the mic-capture reconcile applied (see
    /// AudioService+MicCapture).
    var micCapture = MicCaptureState()

    // Timestamps for Sentry breadcrumb durations (metadata only — no audio bytes).
    private var recordingStartedAt: Date?
    private var playbackStartedAt: Date?
    /// When the last clip played to its end — `prepareForRecording` waits out
    /// the route's tail after it (#243.4).
    private var playbackEndedAt: ContinuousClock.Instant?

    // Session-level NotificationCenter observer tokens.
    // NSObjectProtocol is not Sendable in Swift 6, and `deinit` runs nonisolated even
    // on a @MainActor class — boxed in OSAllocatedUnfairLock (same pattern as the
    // streaming PCM accumulator below) so deinit can read them without
    // `nonisolated(unsafe)`. Set once on @MainActor (setupAudioSession), read once
    // in deinit — always uncontended.
    private let routeChangeObserver = OSAllocatedUnfairLock<NSObjectProtocol?>(initialState: nil)
    private let interruptionObserver = OSAllocatedUnfairLock<NSObjectProtocol?>(initialState: nil)

    deinit {
        // Clean up observers
        if let observer = routeChangeObserver.withLock({ $0 }) {
            notificationCenter.removeObserver(observer)
        }
        if let observer = interruptionObserver.withLock({ $0 }) {
            notificationCenter.removeObserver(observer)
        }
    }

    // MARK: - Audio Session Setup

    /// The `AVAudioSession.CategoryOptions` for a given audio mode.
    ///
    /// Pure (no session activation, no I/O) so the option set is unit-testable on the
    /// simulator without touching a live `AVAudioSession` — RS-18 / #59.3. The literal
    /// "real instance + setupAudioSession" guard was reworked to this seam because
    /// `setupAudioSession` calls `setActive(true)`, which is the suspected cause of the
    /// HangsTests hang on the sim.
    ///
    /// #104 founder decision (car Bluetooth audio bugs) — the two modes now carry
    /// deliberately different Bluetooth contracts:
    /// - **Media Mode**: A2DP output only, no `.allowBluetoothHFP`. The car never
    ///   negotiates a Bluetooth SCO link, so it never shows a "phone call" UI. Input
    ///   falls back to the iPhone's built-in mic (A2DP is output-only) — users who
    ///   want the Bluetooth/AirPods mic should switch to Call Mode instead. This
    ///   intentionally supersedes the #59.3 blanket-HFP fix that put HFP in every
    ///   mode.
    /// - **Call Mode**: `.allowBluetoothHFP` + `.allowBluetoothA2DP`. The car/BT mic
    ///   is reachable via HFP and the car shows a "phone call" UI, which the user
    ///   accepts by design.
    nonisolated static func categoryOptions(for mode: AudioMode) -> AVAudioSession.CategoryOptions {
        // #243.1 (founder, TF 2026-11-22): the quiz STOPS music and podcasts,
        // it no longer ducks them — ducked music under the questions was still
        // too much. No mixing option at all makes the session non-mixable, so
        // activating it interrupts other audio; `deactivateSession()` notifies
        // others at quiz end so the player's music may resume. A silent quiz
        // never applies this session and leaves music playing.
        var options: AVAudioSession.CategoryOptions
        switch mode.id {
        case "media":
            // Media Mode: A2DP output only. No HFP — the car never opens a Bluetooth
            // SCO link, so no "phone call" UI. Input is the iPhone's built-in mic;
            // AirPods-mic users should use Call Mode instead (#104 founder decision).
            options = [.defaultToSpeaker, .allowBluetoothA2DP]
        case "call":
            // Call Mode: HFP + A2DP (Bluetooth mic enabled; shows "phone call" in car,
            // accepted by design).
            options = [.defaultToSpeaker, .allowBluetoothHFP, .allowBluetoothA2DP]
        default:
            // Fallback to call mode.
            options = [.defaultToSpeaker, .allowBluetoothHFP, .allowBluetoothA2DP]
        }
        return options
    }

    /// Options for the QUIET Home command-listening session (#136, founder
    /// decision B): external audio (Spotify, podcasts) must keep playing while
    /// the app merely listens for "start" on Home — no ducking, no
    /// interruption. `.allowBluetoothA2DP` keeps the output route on the car /
    /// headphones so activation doesn't yank playback onto the phone speaker;
    /// no HFP so the car never shows a call UI before a quiz exists. Pure for
    /// the same simulator-testability reason as `categoryOptions(for:)`.
    nonisolated static var quietListeningCategoryOptions: AVAudioSession.CategoryOptions {
        [.mixWithOthers, .allowBluetoothA2DP, .defaultToSpeaker]
    }

    /// The ONE audio-session configuration a quiz runs under (#171).
    ///
    /// Question read, command listening, answer recording and feedback read all
    /// share it: `setupAudioSession` applies it once at quiz start and nothing
    /// re-configures the session until the quiz ends. The previous
    /// per-utterance `.playAndRecord` ↔ `.playback` swap bought ~6 dB on the TTS
    /// read but made loudness audibly jump twice per question (founder, TF
    /// 2026-09-05) — the swap is gone; a louder read belongs on the TTS asset,
    /// not on a session mutation. Pure for the same simulator-testability
    /// reason as `categoryOptions(for:)`.
    /// #204.4: `echoCancelledInput` swaps `.spokenAudio` for `.default`, the
    /// only `.playAndRecord` mode Apple's echo-cancelled input works in.
    nonisolated static func quizSessionConfiguration(
        for mode: AudioMode,
        echoCancelledInput: Bool = false
    ) -> SessionConfiguration {
        SessionConfiguration(
            category: .playAndRecord,
            mode: echoCancelledInput ? .default : .spokenAudio,
            options: categoryOptions(for: mode)
        )
    }

    struct SessionConfiguration: Equatable, Sendable {
        let category: AVAudioSession.Category
        let mode: AVAudioSession.Mode
        let options: AVAudioSession.CategoryOptions
    }

    nonisolated static let quietListeningConfiguration = SessionConfiguration(
        category: .playAndRecord,
        mode: .default,
        options: quietListeningCategoryOptions
    )

    /// Whether the quiz start must deactivate the live session before applying
    /// the quiz configuration (#263, founder car test TF 98: Spotify kept
    /// playing when a quiz started).
    ///
    /// iOS interrupts other apps' audio only at the moment a non-mixable
    /// session ACTIVATES. Starting from Home, the session is already active
    /// under the quiet mixable options (#136), so changing the options and
    /// calling `setActive(true)` again activated nothing and the music played
    /// on (#243.1 never took effect on that path). A session left mixable must
    /// go inactive first; one that is already non-mixable has interrupted
    /// others already. Pure for the same simulator-testability reason as
    /// `categoryOptions(for:)`.
    nonisolated static func quizStartMustReactivate(liveOptions: AVAudioSession.CategoryOptions) -> Bool {
        !liveOptions.isDisjoint(with: [.mixWithOthers, .duckOthers])
    }

    func setupAudioSession(mode: AudioMode) throws {
        sessionQueue.waitForPendingSwitches() // never overtaken by a quiet switch in flight
        let session = AVAudioSession.sharedInstance()

        // #263: without notifying others, so the player's music is not told to
        // resume a moment before the quiz session stops it. The callers stop
        // the command listener's engine first (#171), so no I/O is cut here.
        if Self.quizStartMustReactivate(liveOptions: session.categoryOptions) {
            let otherAudioPlaying = session.isOtherAudioPlaying
            do {
                try session.setActive(false)
            } catch {
                Logger.audio.warning("⚠️ Quiet session deactivation before the quiz failed: \(error.localizedDescription, privacy: .public)")
            }
            SentryLog.info("quiz start reactivated the session to stop other audio", category: .audio, attributes: [
                "otherAudioPlaying": otherAudioPlaying,
                "outputPort": VoiceProcessingPolicy.currentOutputPort(),
            ])
        }

        // Store current mode
        currentAudioMode = mode

        // The whole-quiz configuration (pure helper above).
        let configuration = Self.quizSessionConfiguration(for: mode)

        switch mode.id {
        case "media":
            Logger.audio.info("🎤 Audio session: Media Mode (A2DP output, built-in mic, no HFP)")
        case "call":
            Logger.audio.info("🎤 Audio session: Call Mode (HFP + A2DP)")
        default:
            Logger.audio.warning("⚠️ Unknown audio mode '\(mode.id, privacy: .public)', defaulting to Call Mode")
        }

        // Configure for background playback and recording
        // .defaultToSpeaker forces output to speaker instead of receiver (louder audio)
        // .allowBluetoothHFP enables Bluetooth microphone input (Hands-Free Profile)
        // .allowBluetoothA2DP enables high-quality Bluetooth playback (A2DP)
        // No mixing option (see categoryOptions): activating stops other audio.
        try session.setCategory(
            configuration.category,
            mode: configuration.mode,
            options: configuration.options
        )
        appliedSessionConfiguration = configuration

        try session.setActive(true)

        registerSessionObservers()

        // #204.4 / #204.5: route-dependent, so decided on the live route.
        micCapture.quizModeId = mode.id
        reconcileMicCapture()

        Logger.audio.info("🎤 Audio session configured for background playback and recording")
    }

    /// Configure and activate the QUIET Home listening session (#136, founder
    /// decision B): `.playAndRecord` so the command mic can run, but with
    /// `quietListeningCategoryOptions` — external audio keeps playing, nothing
    /// is ducked or interrupted. The full quiz session (with ducking) is
    /// applied only by the `startNewQuiz` path via `setupAudioSession(mode:)`;
    /// that one stops other audio (#243.1).
    ///
    /// CARQUIZ-X: `setCategory` / `setActive` wait on the system audio daemon
    /// (seconds when it is busy), so they run on `sessionQueue`, off the main
    /// thread. A call while this session is already active does no session
    /// work at all; it only waits for a switch still in flight.
    func setupQuietListeningSession() async throws {
        let configuration = Self.quietListeningConfiguration
        guard appliedSessionConfiguration != configuration || !isSessionActive else {
            await sessionQueue.pendingSwitchesFinished()
            return
        }
        resetMicCapture() // #204.4 / #204.5 are quiz-only
        // Recorded at request time, in main-actor order, so a setup requested
        // after this one always overwrites it, never the other way round.
        appliedSessionConfiguration = configuration
        isSessionActive = true
        registerSessionObservers()
        do {
            try await sessionQueue.apply(configuration)
        } catch {
            isSessionActive = false // the next call tries again
            throw error
        }

        Logger.audio.info("🎤 Audio session configured for quiet Home listening (mixable, no ducking)")
    }

    func setupPlaybackOnlySession() throws {
        sessionQueue.waitForPendingSwitches()
        let session = AVAudioSession.sharedInstance()
        let configuration = SessionConfiguration(category: .playback, mode: .default, options: [.mixWithOthers])
        resetMicCapture()
        try session.setCategory(configuration.category, mode: configuration.mode, options: configuration.options)
        appliedSessionConfiguration = configuration
        try session.setActive(true)
        registerSessionObservers()
        Logger.audio.info("Audio session configured for playback only (mixable, no microphone)")
    }

    /// Leaves any recording-capable session (the quiz's, with its ducking) as
    /// it is; otherwise applies the quiet Home session, so music keeps playing.
    /// Still synchronous (text dictation), but ordered on `sessionQueue`.
    func ensureRecordingSession() throws {
        sessionQueue.waitForPendingSwitches()
        guard AVAudioSession.sharedInstance().category != .playAndRecord else { return }
        let configuration = Self.quietListeningConfiguration
        resetMicCapture()
        try sessionQueue.applyNow(configuration)
        appliedSessionConfiguration = configuration
        isSessionActive = true
        registerSessionObservers()
    }

    /// Observe route changes (Bluetooth connect/disconnect) and session
    /// interruptions. Called from every session-configuration path
    /// (`setupAudioSession`, `setupQuietListeningSession`) — remove the previous
    /// observer first or duplicate registrations pile up and every handler fires
    /// N times. Internal (not private) so a test can wire the observers without
    /// configuring a hardware session first.
    func registerSessionObservers() {
        if let existingRouteObserver = routeChangeObserver.withLock({ $0 }) {
            notificationCenter.removeObserver(existingRouteObserver)
        }
        let routeObserver = notificationCenter.addObserver(
            forName: AVAudioSession.routeChangeNotification,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            // Already on main queue, can call directly
            self?.handleRouteChange(notification)
        }
        routeChangeObserver.withLock { $0 = routeObserver }

        // Same duplicate-registration guard as the route observer above.
        if let existingInterruptionObserver = interruptionObserver.withLock({ $0 }) {
            notificationCenter.removeObserver(existingInterruptionObserver)
        }
        let interruptObserver = notificationCenter.addObserver(
            forName: AVAudioSession.interruptionNotification,
            object: AVAudioSession.sharedInstance(),
            queue: .main
        ) { [weak self] notification in
            self?.handleInterruption(notification)
        }
        interruptionObserver.withLock { $0 = interruptObserver }
    }

    /// Deactivate the audio session and notify other apps so background music
    /// (Spotify, podcasts) can resume at full volume after the quiz ends.
    /// Safe to call when already inactive — failures are logged, never thrown.
    func deactivateSession() {
        sessionQueue.waitForPendingSwitches()
        isSessionActive = false
        let session = AVAudioSession.sharedInstance()
        do {
            try session.setActive(false, options: [.notifyOthersOnDeactivation])
            Logger.audio.info("🔇 Audio session deactivated (notified others)")
        } catch {
            Logger.audio.error("❌ Failed to deactivate audio session: \(error.localizedDescription, privacy: .public)")
            let crumb = Breadcrumb(level: .error, category: "audio.session_deactivate")
            crumb.message = "setActive(false) failed"
            crumb.setData(["error": error.localizedDescription])
            SentryBreadcrumb.add(crumb)
        }
    }

    /// Re-activate the audio session before a TTS utterance — the ONLY session
    /// work a read performs (#171).
    ///
    /// It does NOT touch category, mode or options: the quiz holds the single
    /// configuration `setupAudioSession` applied at quiz start (see
    /// `quizSessionConfiguration`). The previous code swapped
    /// `.playAndRecord` → `.playback` per utterance in Media Mode for ~6 dB of
    /// output gain, which the founder heard as the volume jumping twice per
    /// question (TF 2026-09-05); in Call Mode it was already skipped so the
    /// Bluetooth SCO link could not flap (#104). Holding one configuration is
    /// now the rule for both modes.
    ///
    /// The re-activation itself stays: after the command-listener mic engine
    /// has run, AVPlayer otherwise stalls in `.waitingToPlayAtSpecifiedRate`
    /// and the 5 s stall timer fires `AudioError.playbackFailed` — TTS never
    /// speaks.
    private func activateSessionForPlayback() throws {
        sessionQueue.waitForPendingSwitches()
        try AVAudioSession.sharedInstance().setActive(true)
    }

    /// Switch audio mode dynamically (e.g., during quiz)
    /// - Parameter mode: New audio mode to activate
    func switchAudioMode(_ mode: AudioMode) async throws {
        guard mode.id != currentAudioMode.id else {
            Logger.audio.debug("🔄 Audio mode already set to \(mode.name, privacy: .public), skipping switch")
            return
        }

        // Stop any active recording/playback first
        if isRecording {
            _ = try? await stopRecording()
        }
        if isPlaying {
            await stopPlayback() // Now async
        }

        // Deactivate current session
        sessionQueue.waitForPendingSwitches()
        try AVAudioSession.sharedInstance().setActive(false)

        // Reconfigure with new mode
        try setupAudioSession(mode: mode)

        Logger.audio.info("🔄 Audio mode switched to: \(mode.name, privacy: .public)")
    }

    /// The reason a route-change notification carries, decoded from the system
    /// payload (`NSNumber` raw value under `AVAudioSessionRouteChangeReasonKey`).
    /// Pure and static so the decoding is unit-testable by posting the notification
    /// iOS would post (#180 track G); `handleRouteChange` only dispatches on it.
    nonisolated static func routeChangeReason(from notification: Notification) -> AVAudioSession.RouteChangeReason? {
        guard let reasonValue = notification.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt else {
            return nil
        }
        return AVAudioSession.RouteChangeReason(rawValue: reasonValue)
    }

    private nonisolated func handleRouteChange(_ notification: Notification) {
        guard let change = AudioService.routeChange(from: notification) else {
            return
        }
        let reason = change.reason

        // #185 track C: structured, queryable — where the sound went and why.
        AudioService.logRouteChange(change)

        // #131 Track E: breadcrumb every route change (reason only, no PII)
        // for Sentry correlation.
        let routeCrumb = Breadcrumb(level: .info, category: "audio.route_change")
        routeCrumb.message = "Audio route changed"
        routeCrumb.setData(["reason": String(describing: reason)])
        SentryBreadcrumb.add(routeCrumb)

        switch reason {
        case .newDeviceAvailable:
            // Bluetooth connected
            Logger.audio.info("🎧 Bluetooth device connected")
            // Refresh available devices on main actor
            Task { @MainActor in
                self.refreshAvailableDevices()
            }
        case .oldDeviceUnavailable:
            // Bluetooth disconnected - gracefully fall back to built-in mic
            Logger.audio.info("🎧 Bluetooth device disconnected, using built-in microphone")
            // Refresh available devices on main actor
            Task { @MainActor in
                self.refreshAvailableDevices()
                self.updateCurrentInputDevice()
            }
        default:
            // #200: the headphones on the output route follow every route change
            // (a category change can move the sound to or from Bluetooth).
            Task { @MainActor in
                self.refreshAvailableDevices()
            }
        }

        // #185 track C: the owner re-evaluates the listener's voice processing
        // (a live voice-processing engine hides the car's A2DP from the route).
        Task { @MainActor in
            self.onRouteChange?(change)
        }
    }

    /// What an interruption's `.began` phase must tear down. Pure + static so the
    /// routing decision is unit-testable without real audio hardware (the streaming
    /// engine is never live on the Simulator). #67 Part A: the streaming PCM path
    /// must route to `stopStreamingRecording()`, NOT the batch `stopRecording()`,
    /// which never tears down the AVAudioEngine — the stranded-recording-after-a-call bug.
    enum InterruptionTeardown: Equatable {
        case streaming
        case batch
        case none
    }

    static func interruptionTeardown(isStreaming: Bool, isRecording: Bool) -> InterruptionTeardown {
        if isStreaming { return .streaming }
        if isRecording { return .batch }
        return .none
    }

    /// Whether an interruption's `.ended` phase should reactivate the audio session.
    /// Pure so the decision is unit-testable without a live `AVAudioSession` (mirrors
    /// `interruptionTeardown` above). #100.3: previously `.ended` only logged and never
    /// reactivated, so a mic tap on the same question afterward ran against a session
    /// iOS had deactivated and failed with "Recording failed" — repeatable until a TTS
    /// replay happened to reactivate the session.
    nonisolated static func shouldResumeSession(options: AVAudioSession.InterruptionOptions) -> Bool {
        options.contains(.shouldResume)
    }

    /// What an interruption notification says, decoded from the system payload
    /// (`NSNumber` raw values under the `AVAudioSessionInterruption*Key`s). Pure and
    /// static so the decoding is unit-testable by posting the notification iOS would
    /// post (#180 track G); the real handler below and `MockAudioService` both
    /// dispatch on this, so a wrong key or raw-value cast can't hide behind the mock.
    enum InterruptionPhase: Equatable, Sendable {
        case began
        case ended(shouldResume: Bool)
    }

    nonisolated static func interruptionPhase(from notification: Notification) -> InterruptionPhase? {
        guard let userInfo = notification.userInfo,
              let typeValue = userInfo[AVAudioSessionInterruptionTypeKey] as? UInt,
              let type = AVAudioSession.InterruptionType(rawValue: typeValue)
        else {
            return nil
        }
        switch type {
        case .began:
            return .began
        case .ended:
            let optionsRawValue = (userInfo[AVAudioSessionInterruptionOptionKey] as? UInt) ?? 0
            let options = AVAudioSession.InterruptionOptions(rawValue: optionsRawValue)
            return .ended(shouldResume: shouldResumeSession(options: options))
        @unknown default:
            return nil
        }
    }

    /// Handle audio session interruptions (phone calls, Siri, other apps)
    private nonisolated func handleInterruption(_ notification: Notification) {
        // Decoded here (not inside the Task) because `userInfo` ([AnyHashable: Any])
        // is not Sendable and can't be captured across the actor-isolation boundary.
        guard let phase = AudioService.interruptionPhase(from: notification) else {
            return
        }

        Task { @MainActor in
            switch phase {
            case .began:
                self.isSessionActive = false // iOS deactivated it
                // Interruption started - stop any active operations to prevent corruption.
                // #67 Part A: route to the correct teardown. The streaming PCM path holds an
                // AVAudioEngine that the batch stopRecording() never stops — misrouting it
                // strands the recording after the call.
                switch AudioService.interruptionTeardown(
                    isStreaming: self.audioEngine != nil,
                    isRecording: self.isRecording
                ) {
                case .streaming:
                    self.stopStreamingRecording()
                case .batch:
                    _ = try? await self.stopRecording()
                case .none:
                    break
                }
                // Notify the owner on EVERY interruption: the quiz answer records
                // on the shared listener engine (#184), not on one of ours, and
                // was left stranded in .recording when only the streaming branch
                // notified (#208.8). The owner no-ops unless it is recording.
                self.onInterruptionBegan?()
                if self.isPlaying {
                    await self.stopPlayback()
                }
                Logger.audio.warning("⚠️ Audio session interrupted")
            case let .ended(shouldResume):
                // Interruption ended (e.g. a phone call hung up). If the system says
                // it's safe to resume, reactivate the session now — otherwise a mic
                // tap on the same question runs against a session iOS deactivated and
                // fails with "Recording failed" until a TTS replay reactivates it (#100.3).
                if shouldResume {
                    self.sessionQueue.waitForPendingSwitches()
                    do {
                        try AVAudioSession.sharedInstance().setActive(true)
                        Logger.audio.info("✅ Audio session interruption ended, reactivated (.shouldResume)")
                    } catch {
                        Logger.audio.error("❌ Failed to reactivate audio session after interruption: \(error.localizedDescription, privacy: .public)")
                        let crumb = Breadcrumb(level: .error, category: "audio.session_reactivate")
                        crumb.message = "setActive(true) failed after interruption ended"
                        crumb.setData(["error": error.localizedDescription])
                        SentryBreadcrumb.add(crumb)
                    }
                } else {
                    Logger.audio.info("✅ Audio session interruption ended (no resume option)")
                }
            }
        }
    }

    // MARK: - Device Management

    /// Refresh list of available input devices
    func refreshAvailableDevices() {
        let session = AVAudioSession.sharedInstance()

        // #200: read first, the no-inputs early return below must not skip it.
        bluetoothOutputDevices = session.currentRoute.outputs
            .filter { $0.portType == .bluetoothA2DP || $0.portType == .bluetoothLE }
            .map { AudioDevice.from(port: $0) }

        guard let inputs = session.availableInputs else {
            availableInputDevices = []
            Logger.audio.debug("🎤 No input devices available")
            return
        }

        availableInputDevices = inputs.map { AudioDevice.from(port: $0) }

        // Local var (not `self.availableInputDevices` inline) — the os.Logger string
        // interpolation builder is an autoclosure context, where SwiftFormat's
        // redundantSelf rule strips the required explicit `self.` on every reformat.
        let deviceNames = availableInputDevices.map { $0.name }
        Logger.audio.debug("🎤 Available input devices: \(deviceNames, privacy: .public)")

        // Update current device state
        updateCurrentInputDevice()
    }

    /// Update the current input device based on session's preferred input
    private func updateCurrentInputDevice() {
        let session = AVAudioSession.sharedInstance()

        if let preferredInput = session.preferredInput {
            currentInputDevice = AudioDevice.from(port: preferredInput)
        } else {
            // No preferred input = automatic selection
            currentInputDevice = nil
        }

        // Local var — see the deviceNames comment above (autoclosure + redundantSelf).
        let deviceName = currentInputDevice?.name ?? "Automatic"
        Logger.audio.debug("🎤 Current input device: \(deviceName, privacy: .public)")
    }

    /// Set preferred input device
    /// - Parameter device: Device to use, or nil for automatic selection
    func setPreferredInputDevice(_ device: AudioDevice?) throws {
        let session = AVAudioSession.sharedInstance()
        // #204.5: the player's choice replaces any built-in mic pin of ours.
        micCapture.pinnedBuiltInMicUID = nil

        if let device = device, !device.isAutomatic {
            // Find matching AVAudioSessionPortDescription
            guard let inputs = session.availableInputs,
                  let port = inputs.first(where: { $0.uid == device.id })
            else {
                throw AudioError.deviceNotFound
            }

            try session.setPreferredInput(port)
            currentInputDevice = device

            Logger.audio.info("🎤 Set preferred input: \(device.name, privacy: .public)")
        } else {
            // Clear preference - let iOS choose automatically
            try session.setPreferredInput(nil)
            currentInputDevice = nil

            Logger.audio.info("🎤 Cleared preferred input (automatic selection)")
        }
    }

    // MARK: - Microphone Permission

    var microphonePermissionStatus: MicrophonePermissionStatus {
        switch AVAudioApplication.shared.recordPermission {
        case .granted: .granted
        case .denied: .denied
        default: .undetermined
        }
    }

    func requestMicrophonePermission() async -> Bool {
        await withCheckedContinuation { continuation in
            AVAudioApplication.requestRecordPermission { granted in
                Logger.audio.info("🎤 Microphone permission: \(granted ? "granted" : "denied", privacy: .public)")
                continuation.resume(returning: granted)
            }
        }
    }

    // MARK: - Recording

    /// Prepares audio system for recording by stopping playback and waiting for hardware
    ///
    /// stopPlayback() now guarantees cleanup is complete before returning,
    /// eliminating the need for polling. We only need hardware settle time.
    func prepareForRecording() async {
        // Stop any active playback - this is now a blocking operation
        await stopPlayback()

        // Hardware settle time - AVAudioSession needs time to release playback resources
        // and transition to recording mode. Without this delay, recording may start
        // before hardware is ready, resulting in empty/corrupt recordings (28 bytes).
        // #243.4: after a clip, also until the route has finished sounding it.
        let settle = Self.recordingSettle(
            sincePlaybackEnded: playbackEndedAt.map { ContinuousClock.now - $0 },
            outputLatency: AVAudioSession.sharedInstance().outputLatency
        )
        try? await Task.sleep(for: settle)

        Logger.audio.debug("🎤 Audio system ready for recording")
    }

    func startRecording() throws {
        // Create temporary file URL
        let tempDir = FileManager.default.temporaryDirectory
        let fileName = "recording_\(UUID().uuidString).m4a"
        let fileURL = tempDir.appendingPathComponent(fileName)

        // Configure audio recorder settings for voice
        // 16kHz sample rate is sufficient for speech (voice range ~85-255Hz fundamentals)
        // Benefits: ~2.75x smaller files, faster upload, faster Whisper processing
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
            AVSampleRateKey: 16000.0, // Voice-optimized (was 44100)
            AVNumberOfChannelsKey: 1, // Mono for voice
            AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue,
            AVEncoderBitRateKey: 32000, // 32kbps sufficient for 16kHz voice
        ]

        audioRecorder = try AVAudioRecorder(url: fileURL, settings: settings)
        audioRecorder?.delegate = self

        // Try to start recording with retry logic
        // record() can fail if audio session isn't fully ready after playback
        var started = false

        for attempt in 1 ... 3 {
            started = audioRecorder?.record() ?? false
            if started {
                break
            }

            // Log retry attempt
            Logger.audio.warning("⚠️ Recording attempt \(attempt, privacy: .public) failed, retrying...")

            // Exponential backoff: 100ms, 200ms, 400ms
            let delayNs = UInt64(100_000_000 * (1 << (attempt - 1)))

            // Use RunLoop to wait without blocking @MainActor
            // We can't use Task.sleep in a non-async function
            let delaySeconds = Double(delayNs) / 1_000_000_000
            RunLoop.current.run(until: Date().addingTimeInterval(delaySeconds))
        }

        guard started else {
            audioRecorder = nil
            Logger.audio.error("❌ Recording failed to start after 3 attempts")
            // Log audio session state for diagnostics
            let session = AVAudioSession.sharedInstance()
            Logger.audio.error("   Session category: \(session.category.rawValue, privacy: .public)")
            Logger.audio.error("   Session mode: \(session.mode.rawValue, privacy: .public)")
            Logger.audio.error("   Input available: \(session.isInputAvailable, privacy: .public)")
            throw AudioError.recordingFailed
        }

        isRecording = true
        recordingStartedAt = Date()

        Logger.audio.info("🎤 Started recording to: \(fileName, privacy: .public)")

        let crumb = Breadcrumb(level: .info, category: "audio.record_start")
        crumb.message = "Batch M4A recording started"
        crumb.setData(["format": "m4a", "sample_rate": 16000])
        SentryBreadcrumb.add(crumb)
    }

    func stopRecording() async throws -> Data {
        guard let recorder = audioRecorder else {
            throw AudioError.noActiveRecording
        }

        recorder.stop()
        isRecording = false

        let url = recorder.url

        Logger.audio.info("🎤 Stopped recording")

        // Read the recorded audio data
        let data = try Data(contentsOf: url)

        // Validate minimum recording size
        // M4A header alone is ~28 bytes, a 1-second 16kHz mono recording is ~2KB minimum
        // Use 500 bytes as threshold to catch empty/corrupt recordings
        let minimumValidSize = 500
        guard data.count >= minimumValidSize else {
            Logger.audio.error("❌ Recording too short: \(data.count, privacy: .public) bytes (minimum: \(minimumValidSize, privacy: .public))")
            try? FileManager.default.removeItem(at: url)
            audioRecorder = nil
            throw AudioError.recordingTooShort
        }

        // Clean up temporary file
        try? FileManager.default.removeItem(at: url)

        audioRecorder = nil

        Logger.audio.debug("🎤 Recording data: \(data.count, privacy: .public) bytes")

        let duration = recordingStartedAt.map { Date().timeIntervalSince($0) } ?? 0
        recordingStartedAt = nil
        let crumb = Breadcrumb(level: .info, category: "audio.record_stop")
        crumb.message = "Batch M4A recording stopped"
        crumb.setData([
            "duration_ms": Int(duration * 1000),
            "bytes": data.count,
        ])
        SentryBreadcrumb.add(crumb)

        return data
    }

    // MARK: - Streaming PCM Recording (AVAudioEngine)

    private var audioEngine: AVAudioEngine?

    /// See `AudioServiceProtocol.isStreamingEngineActive` — the shared-engine
    /// liveness signal that backs the mutual single-engine guard (#109).
    var isStreamingEngineActive: Bool { audioEngine != nil }

    /// Monotonic token invalidating in-flight streaming starts. `startStreamingRecording`
    /// suspends for up to ~2s in the settle wait with `audioEngine` still nil; a
    /// teardown arriving in that window (scene-phase background, stop command) would
    /// otherwise be a no-op and the engine would start *after* it, leaving the mic
    /// hot. `stopStreamingRecording` bumps this even when no engine is live, and the
    /// start bails after the wait when the generation moved.
    private(set) var streamingGeneration = 0

    /// Pure hardware-format validity check. The format can read 0 Hz / 0 ch
    /// transiently right after an audio route change (Bluetooth connect/disconnect,
    /// a category switch) while the route settles. Unit-testable without live
    /// hardware.
    nonisolated static func isValidHardwareFormat(sampleRate: Double, channelCount: AVAudioChannelCount) -> Bool {
        sampleRate > 0 && channelCount > 0
    }

    /// Outcome of `waitForValidHardwareFormat`: how many reads it took to settle, or
    /// that it never settled within the timeout.
    enum HardwareFormatWaitOutcome: Equatable {
        case success(attempts: Int)
        case timeout
    }

    /// Bounded settle-wait: calls `readFormat` immediately, then again roughly every
    /// `intervalMs` until `isValidHardwareFormat` passes or `timeoutMs` total has
    /// elapsed. Extracted from `startStreamingRecording` so the retry policy is
    /// unit-testable with a scripted reader — no live `AVAudioEngine`/`AVAudioSession`
    /// required.
    nonisolated static func waitForValidHardwareFormat(
        intervalMs: UInt64 = 150,
        timeoutMs: UInt64 = 2000,
        readFormat: () -> (sampleRate: Double, channelCount: AVAudioChannelCount),
        sleep: (UInt64) async throws -> Void = { try await Task.sleep(nanoseconds: $0 * 1_000_000) }
    ) async throws -> HardwareFormatWaitOutcome {
        var attempts = 0
        var elapsedMs: UInt64 = 0
        while true {
            attempts += 1
            let format = readFormat()
            if isValidHardwareFormat(sampleRate: format.sampleRate, channelCount: format.channelCount) {
                return .success(attempts: attempts)
            }
            elapsedMs += intervalMs
            guard elapsedMs <= timeoutMs else {
                return .timeout
            }
            try await sleep(intervalMs)
        }
    }

    /// Start streaming PCM recording via AVAudioEngine.
    /// Calls `onChunk` with raw 16kHz 16-bit mono PCM data at regular intervals.
    /// Use `stopStreamingRecording()` to stop.
    ///
    /// The hardware input format can read 0 Hz / 0 ch transiently while an audio
    /// route settles (e.g. right after a Bluetooth connect/disconnect or a category
    /// switch) — `waitForValidHardwareFormat` retries for up to ~2s before giving up.
    func startStreamingRecording(onChunk: @escaping PCMChunkHandler) async throws {
        // Single-engine invariant (#64/#77/#109): never overwrite a live engine. A
        // second concurrent start — e.g. a quiz auto-record timer firing while the
        // feedback sheet already holds the mic — must fail loud here rather than
        // silently strand the first engine by overwriting `audioEngine` below (the
        // two-engine crash class). The callers' mutual guards should prevent ever
        // reaching this, but this is the structural backstop.
        guard audioEngine == nil else {
            Logger.audio.error("🎤 Streaming start refused — an audio engine is already active")
            throw AudioError.recordingFailed
        }

        // Target format: 16kHz, 16-bit, mono (matching ElevenLabs pcm_16000)
        guard let targetFormat = AVAudioFormat(
            commonFormat: .pcmFormatInt16,
            sampleRate: 16000.0,
            channels: 1,
            interleaved: true
        ) else {
            throw AudioError.recordingFailed
        }

        // Capture the generation before suspending; a stopStreamingRecording() during
        // the settle wait bumps it, and the check below aborts the start.
        let startedGeneration = streamingGeneration

        // Probe the settling route directly off AVAudioSession — it reflects the live
        // hardware sample rate / channel count without instantiating anything. A
        // throwaway `AVAudioEngine()` per probe would deallocate while the shared HW
        // AudioUnit is still settling a Bluetooth route, using the unit after free
        // (EXC_BAD_ACCESS in AVAudioIONodeImpl::GetOutputFormat — Sentry CARQUIZ-A).
        // The single real engine is created once below, only after the format settles.
        let waitStart = Date()
        let outcome = try await Self.waitForValidHardwareFormat(
            readFormat: {
                let session = AVAudioSession.sharedInstance()
                return (session.sampleRate, AVAudioChannelCount(session.inputNumberOfChannels))
            }
        )

        switch outcome {
        case let .success(attempts) where attempts > 1:
            let elapsedMs = Int(Date().timeIntervalSince(waitStart) * 1000)
            Logger.audio.info("🎤 Streaming: hardware format settled after \(attempts, privacy: .public) attempts (\(elapsedMs, privacy: .public)ms)")
            let settleCrumb = Breadcrumb(level: .info, category: "audio.record_start")
            settleCrumb.message = "input format settled after \(elapsedMs)ms"
            settleCrumb.setData(["attempts": attempts, "elapsed_ms": elapsedMs])
            SentryBreadcrumb.add(settleCrumb)
        case .success:
            break
        case .timeout:
            let session = AVAudioSession.sharedInstance()
            Logger.audio.error("🎤 Streaming: invalid hardware format: \(session.sampleRate, privacy: .public)Hz, \(session.inputNumberOfChannels, privacy: .public)ch")
            throw AudioError.recordingFailed
        }

        // A teardown raced the settle wait — recording must stay stopped, and the
        // caller must NOT fall back to batch recording (see the CancellationError
        // handling in RecordingCoordinator+Capture).
        guard startedGeneration == streamingGeneration else {
            Logger.audio.info("🎤 Streaming: start cancelled by teardown during settle wait")
            throw CancellationError()
        }

        // Real engine used for the recording itself — created fresh (mirrors the
        // probes above) after the format has settled.
        let engine = AVAudioEngine()
        let inputNode = engine.inputNode
        // #184 track A: the streaming answer engine gets the SAME voice processing
        // as the command listener (both or neither — see VoiceProcessingPolicy),
        // armed before the format is read because enabling it changes the format.
        // #185 C: the same route rule decides it, so both engines agree.
        let voiceProcessing = VoiceProcessingPolicy.arm(inputNode)
        let hardwareFormat = inputNode.outputFormat(forBus: 0)
        guard Self.isValidHardwareFormat(sampleRate: hardwareFormat.sampleRate, channelCount: hardwareFormat.channelCount) else {
            // Rare race: the route flipped invalid again right after the wait
            // succeeded. Fail loud rather than start a converter on a bad format.
            Logger.audio.error("🎤 Streaming: hardware format went invalid again after settling: \(hardwareFormat.sampleRate, privacy: .public)Hz, \(hardwareFormat.channelCount, privacy: .public)ch")
            throw AudioError.recordingFailed
        }

        Logger.audio.debug("🎤 Streaming: hardware format: \(hardwareFormat.sampleRate, privacy: .public)Hz, \(hardwareFormat.channelCount, privacy: .public)ch")
        Logger.audio.debug("🎤 Streaming: target format: \(targetFormat.sampleRate, privacy: .public)Hz, \(targetFormat.channelCount, privacy: .public)ch")

        // Create a converter from hardware format to target format
        guard let converter = AVAudioConverter(from: hardwareFormat, to: targetFormat) else {
            throw AudioError.recordingFailed
        }

        // Buffer for accumulating PCM data before sending.
        // OSAllocatedUnfairLock<Data> is Sendable and eliminates nonisolated(unsafe).
        // The tap callback IS serial (AVAudioEngine guarantee), so the lock is always
        // uncontended — overhead is negligible (a single atomic compare-and-swap).
        let chunkInterval = Config.sttStreamingChunkIntervalMs
        let samplesPerChunk = Int(16000.0 * Double(chunkInterval) / 1000.0) // e.g., 4000 samples for 250ms
        let accumulator = OSAllocatedUnfairLock(initialState: Data())

        // Install a tap on the input node.
        // `@Sendable` marks the closure non-isolated — critical, otherwise Swift 6
        // infers @MainActor from the enclosing class and the runtime isolation check
        // crashes when AVAudio invokes the tap on its audio thread (Sentry CARQUIZ-1).
        let bufferSize = AVAudioFrameCount(hardwareFormat.sampleRate * Double(chunkInterval) / 1000.0)
        inputNode.installTap(onBus: 0, bufferSize: bufferSize, format: hardwareFormat) { @Sendable buffer, _ in
            // Belt-and-suspenders guard against division by zero
            guard hardwareFormat.sampleRate > 0 else { return }
            // Convert hardware buffer to 16kHz 16-bit mono
            let frameCapacity = AVAudioFrameCount(
                Double(buffer.frameLength) * targetFormat.sampleRate / hardwareFormat.sampleRate
            )
            guard let convertedBuffer = AVAudioPCMBuffer(
                pcmFormat: targetFormat,
                frameCapacity: frameCapacity
            ) else { return }

            var error: NSError?
            let status = converter.convert(to: convertedBuffer, error: &error) { _, outStatus in
                outStatus.pointee = .haveData
                return buffer
            }

            guard status != .error, error == nil else { return }

            // Extract raw PCM bytes and accumulate
            guard let channelData = convertedBuffer.int16ChannelData else { return }
            let byteCount = Int(convertedBuffer.frameLength) * MemoryLayout<Int16>.size
            let newData = Data(bytes: channelData[0], count: byteCount)

            let targetBytes = samplesPerChunk * MemoryLayout<Int16>.size
            accumulator.withLock { data in
                data.append(newData)
                if data.count >= targetBytes {
                    let chunk = Data(data.prefix(targetBytes))
                    data = data.dropFirst(targetBytes).asData
                    onChunk(chunk)
                }
            }
        }

        engine.prepare()
        try engine.start()

        audioEngine = engine
        isRecording = true
        recordingStartedAt = Date()

        Logger.audio.info("🎤 Streaming PCM recording started (16kHz, 16-bit, mono)")

        let crumb = Breadcrumb(level: .info, category: "audio.record_start")
        crumb.message = "Streaming PCM recording started"
        crumb.setData(["format": "pcm_s16le", "sample_rate": 16000])
        SentryBreadcrumb.add(crumb)
        // #184 track A: queryable (structured) — the car test needs to slice
        // recordings by input route and voice-processing state, which the
        // breadcrumbs above cannot answer.
        SentryLog.info("answer recording started", category: .audio, attributes: [
            "path": "realtime",
            "inputPort": VoiceProcessingPolicy.currentInputPort(),
            "outputPort": VoiceProcessingPolicy.currentOutputPort(),
            "inputHz": hardwareFormat.sampleRate,
            "voiceProcessing": voiceProcessing.armed,
            "vpMode": voiceProcessing.mode.rawValue,
            "sessionMode": VoiceProcessingPolicy.modeName(AVAudioSession.sharedInstance().mode),
        ])
    }

    /// Stop streaming PCM recording. Also invalidates any in-flight
    /// `startStreamingRecording` that is still inside its settle wait — the bump
    /// must happen even when no engine is live yet, or that start would come up
    /// after this teardown and leave the mic recording.
    func stopStreamingRecording() {
        streamingGeneration += 1
        guard let engine = audioEngine else { return }

        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        audioEngine = nil
        isRecording = false

        Logger.audio.info("🎤 Streaming PCM recording stopped")

        let duration = recordingStartedAt.map { Date().timeIntervalSince($0) } ?? 0
        recordingStartedAt = nil
        let crumb = Breadcrumb(level: .info, category: "audio.record_stop")
        crumb.message = "Streaming PCM recording stopped"
        crumb.setData(["duration_ms": Int(duration * 1000)])
        SentryLog.info("answer recording stopped", category: .audio, attributes: [
            "path": "realtime",
            "durationMs": Int(duration * 1000),
        ])
        SentryBreadcrumb.add(crumb)
    }

    // MARK: - Playback

    func playOpusAudio(_ data: Data) async throws -> TimeInterval {
        let operationId = UUID()

        // Cancel any previous playback first
        await stopPlayback()

        // Mark this as the current operation — claim + cancellable handle together
        let stream = beginPlaybackOperation(operationId)

        // Returning must never leave THIS operation registered as current, including
        // the paths that throw before `performPlaybackBody` installs its own cleanup
        // (a failed category switch, an unwritable temp file). Id-gated, so a newer
        // operation's registration is never touched.
        defer { endPlaybackOperation(operationId) }

        // Perform the actual playback
        return try await performPlayback(data: data, operationId: operationId, stream: stream)
    }

    /// Claims `operationId` as the current playback operation and registers the
    /// handle that resumes — or cancels — the caller awaiting it. Deliberately ONE
    /// synchronous step (#133 V12).
    ///
    /// The claim and the registration used to be separated by a real suspension:
    /// `performPlaybackBody` awaits `asset.load(.duration)` before it reaches its
    /// playback setup. A newer playback landing in that window saw `.playing` but
    /// found no continuation, so `stopPlayback()` cancelled nothing — then the older
    /// call woke up, replaced the newer registration, and sat on a stream nothing
    /// would ever feed. Its caller hung forever: `playQuestionAudio`'s tail never
    /// ran, so the thinking-time countdown never armed, the playing-TTS flags stuck
    /// and voice commands stayed dead until the app was restarted. Claiming and
    /// registering as one step makes "there is a current operation" and "that
    /// operation can be cancelled" the same fact.
    ///
    /// Internal (not private) so that contract is unit-testable without a live
    /// AVPlayer — same seam rationale as `streamingGeneration`.
    func beginPlaybackOperation(_ operationId: UUID) -> AsyncThrowingStream<TimeInterval, Error> {
        let (stream, continuation) = AsyncThrowingStream<TimeInterval, Error>.makeStream()
        playbackState = .playing(id: operationId)
        isPlaybackPaused = false
        playbackStreamContinuation = (id: operationId, continuation: continuation)
        return stream
    }

    /// The continuation for `operationId`, or `nil` once a newer playback has taken
    /// over. Every late caller resolves its own operation through this rather than
    /// reading shared playback state.
    func playbackContinuation(for operationId: UUID) -> AsyncThrowingStream<TimeInterval, Error>.Continuation? {
        guard let active = playbackStreamContinuation, active.id == operationId else { return nil }
        return active.continuation
    }

    /// Retracts `operationId`'s registration. No-op once a newer operation replaced
    /// it, so an older call unwinding late cannot strand the newer one's caller.
    func endPlaybackOperation(_ operationId: UUID) {
        guard playbackStreamContinuation?.id == operationId else { return }
        playbackStreamContinuation = nil
    }

    /// Whether the 5-second stall timer armed for a playback operation should fail
    /// it. Both conditions are load-bearing:
    ///
    /// - `isCurrentOperation` — the timer may only judge the operation it was armed
    ///   for. It used to read `audioPlayer`, which by then belonged to a NEWER
    ///   playback, so a superseded operation's timer saw "playing fine", early
    ///   returned, and never rescued its own stranded caller (#133 V12).
    /// - `playerIsPlaying` — within its own operation, only a player that never
    ///   reached `.playing` is a stall. Failing unconditionally aborted every TTS
    ///   longer than 5 s and started the thinking-timer mid-read.
    /// Headroom on top of the route's reported output latency (#243.4).
    nonisolated static let playbackDrainMargin: Duration = .milliseconds(150)

    /// The wait before a recording opens the mic: the 200 ms hardware settle,
    /// and after a clip that just ended, long enough for the route to finish
    /// sounding it. AVPlayer reports the end when its last sample left the app;
    /// a Bluetooth car plays the route's output latency after that (TF drive
    /// 2026-11-23: the mic recorded "…skús to znova." under the answer).
    nonisolated static func recordingSettle(sincePlaybackEnded: Duration?, outputLatency: TimeInterval) -> Duration {
        let hardware = Duration.milliseconds(200)
        guard let sincePlaybackEnded else { return hardware }
        let tail = Duration.milliseconds(Int((outputLatency * 1000).rounded())) + playbackDrainMargin - sincePlaybackEnded
        return max(hardware, tail)
    }

    nonisolated static func shouldFailStalledPlayback(isCurrentOperation: Bool, playerIsPlaying: Bool) -> Bool {
        isCurrentOperation && !playerIsPlaying
    }

    /// Performs the actual audio playback with proper cancellation support.
    ///
    /// Uses AsyncThrowingStream instead of CheckedContinuation. Key safety property:
    /// stream.continuation.finish() is idempotent — calling it from multiple sources
    /// (completion notification, failure notification, stall timer, stopPlayback) is safe.
    /// CheckedContinuation.resume() called twice would crash; this cannot.
    private func performPlayback(
        data: Data,
        operationId: UUID,
        stream: AsyncThrowingStream<TimeInterval, Error>
    ) async throws -> TimeInterval {
        // #171: no category swap — the quiz session configured at quiz start is
        // held for every phase. Only re-activate, so AVPlayer cannot stall after
        // the mic engine has run.
        try activateSessionForPlayback()
        return try await performPlaybackBody(data: data, operationId: operationId, stream: stream)
    }

    private func performPlaybackBody(
        data: Data,
        operationId: UUID,
        stream: AsyncThrowingStream<TimeInterval, Error>
    ) async throws -> TimeInterval {
        // playbackState already claimed and the stream registered by the caller
        // (beginPlaybackOperation) — before any suspension below, by design.

        // Save to temporary file for playback (MP3 for universal AVPlayer compatibility)
        let tempURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("audio_\(operationId).mp3")

        try data.write(to: tempURL)

        // Force flush to disk - prevents AVPlayer from reading incomplete data
        // This is critical for files written immediately before playback
        if let fileHandle = try? FileHandle(forWritingTo: tempURL) {
            try? fileHandle.synchronize()
            try? fileHandle.close()
        }

        Logger.audio.info("🔊 Playing audio: \(data.count, privacy: .public) bytes from \(tempURL.lastPathComponent, privacy: .public)")

        defer {
            try? FileManager.default.removeItem(at: tempURL)
        }

        // Use AVPlayer for codec support (MP3, AAC, etc.)
        let playerItem = AVPlayerItem(url: tempURL)

        // Configure buffering for smoother playback
        playerItem.preferredForwardBufferDuration = 5.0 // Buffer 5 seconds ahead

        audioPlayer = AVPlayer(playerItem: playerItem)

        // IMPORTANT: Disable auto-wait for local files
        // automaticallyWaitsToMinimizeStalling = true is designed for streaming
        // For local files, it causes unnecessary "evaluating buffering rate" delays
        audioPlayer?.automaticallyWaitsToMinimizeStalling = false

        // Get duration before starting playback (async in iOS 18+)
        let asset = playerItem.asset
        let duration = try await asset.load(.duration)
        let durationSeconds = CMTimeGetSeconds(duration)

        Logger.audio.debug("🔊 Audio duration: \(String(format: "%.1f", durationSeconds), privacy: .public)s")

        // A newer playback superseded this one while `asset.load` was suspended
        // above: `stopPlayback()` already finished this operation's stream with
        // CancellationError and the newer call now owns `audioPlayer`. Bail before
        // touching any shared playback state — falling through here used to start
        // the NEWER player, arm observers on this call's orphaned item, and
        // overwrite the newer registration (#133 V12).
        guard let continuation = playbackContinuation(for: operationId) else {
            throw CancellationError()
        }

        isPlaying = true

        // KVO: monitor playback status for stalling diagnostics (logging only)
        let statusObserver = audioPlayer?.observe(\.timeControlStatus, options: [.new]) { player, _ in
            let status = player.timeControlStatus
            let stallReason = player.reasonForWaitingToPlay?.rawValue
            let itemError = player.currentItem?.error
            Task { @MainActor in
                switch status {
                case .waitingToPlayAtSpecifiedRate:
                    Logger.audio.warning("⚠️ Audio playback stalling: \(stallReason ?? "unknown", privacy: .public)")
                    if let itemError {
                        Logger.audio.error("❌ Player item error: \(itemError.localizedDescription, privacy: .public)")
                    }
                case .playing:
                    Logger.audio.debug("▶️ Audio playback started")
                default:
                    break
                }
            }
        }

        // Stall timeout: fail only if THIS operation never reached .playing within 5
        // seconds — see `shouldFailStalledPlayback` for why both conditions matter.
        // If playback already completed or was stopped, continuation.finish(throwing:)
        // is a no-op — safe.
        let stalledTimer = Timer.scheduledTimer(withTimeInterval: 5.0, repeats: false) { [weak self] _ in
            Task { @MainActor [weak self] in
                // #200: a clip held by a pause is not stalled — it waits for the driver.
                guard let self, !isPlaybackPaused else { return }
                guard Self.shouldFailStalledPlayback(
                    isCurrentOperation: playbackContinuation(for: operationId) != nil,
                    playerIsPlaying: audioPlayer?.timeControlStatus == .playing
                ) else { return }
                Logger.audio.warning("⚠️ Playback timeout - audio failed to start within 5 seconds")
                continuation.finish(throwing: AudioError.playbackFailed)
            }
        }

        // Completion notification: yield duration and close stream
        let successObserver = NotificationCenter.default.addObserver(
            forName: .AVPlayerItemDidPlayToEndTime,
            object: playerItem,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.isPlaying = false
                self?.playbackState = .idle
                self?.playbackEndedAt = .now
                Logger.audio.info("🔊 Playback completed")
                self?.emitPlaybackEndBreadcrumb(reason: "completed")
                continuation.yield(durationSeconds)
                continuation.finish()
            }
        }

        // Failure notification: close stream with error
        let failureObserver = NotificationCenter.default.addObserver(
            forName: .AVPlayerItemFailedToPlayToEndTime,
            object: playerItem,
            queue: .main
        ) { [weak self] notification in
            let error = notification.userInfo?[AVPlayerItemFailedToPlayToEndTimeErrorKey] as? Error
            Task { @MainActor [weak self] in
                self?.isPlaying = false
                self?.playbackState = .idle
                Logger.audio.error("❌ Playback failed")
                continuation.finish(throwing: error ?? AudioError.playbackFailed)
            }
        }

        // Clean up all local observers/timer when this scope exits — whether via return,
        // throw, or Task cancellation. The registration retraction is id-gated: a newer
        // playback may already own it by the time this defer runs, and clearing it
        // blindly would strand THAT caller (the mirror image of #133 V12).
        defer {
            NotificationCenter.default.removeObserver(successObserver)
            NotificationCenter.default.removeObserver(failureObserver)
            statusObserver?.invalidate()
            stalledTimer.invalidate()
            endPlaybackOperation(operationId)
        }

        // #200: a pause that landed while the asset loaded holds the clip
        // before its first sample; `resumePlayback()` starts it.
        if !isPlaybackPaused {
            audioPlayer?.play()
        }
        playbackStartedAt = Date()
        Logger.audio.debug("🔊 Started AVPlayer playback")

        let startCrumb = Breadcrumb(level: .info, category: "audio.playback_start")
        startCrumb.message = "AVPlayer playback started"
        startCrumb.setData([
            "bytes": data.count,
            "duration_s": Int(durationSeconds),
        ])
        SentryBreadcrumb.add(startCrumb)

        return try await withTaskCancellationHandler {
            // Await first event from the stream:
            // - .yield(duration) + .finish() → return duration (success)
            // - .finish(throwing: error) → throw error (failure or cancellation)
            // - stream finished without yield → throw CancellationError (stopped)
            for try await playedDuration in stream {
                return playedDuration
            }
            throw CancellationError()
        } onCancel: {
            Task { @MainActor [weak self] in
                await self?.cleanupPlayback(operationId: operationId)
            }
        }
    }

    /// Cleans up playback resources for a specific operation (called from Task cancellation handler).
    /// Finishing the stream causes the awaiting `for try await` to exit; subsequent finish() calls are no-ops.
    private func cleanupPlayback(operationId: UUID) async {
        guard case let .playing(activeId) = playbackState, activeId == operationId else { return }

        playbackContinuation(for: operationId)?.finish(throwing: CancellationError())
        endPlaybackOperation(operationId)

        audioPlayer?.pause()
        audioPlayer = nil
        isPlaying = false
        isPlaybackPaused = false
        playbackState = .idle

        Logger.audio.debug("🔊 Cleaned up playback (id: \(operationId, privacy: .public))")
    }

    func playOpusAudioFromBase64(_ base64: String) async throws -> TimeInterval {
        guard let data = Data(base64Encoded: base64) else {
            throw AudioError.invalidBase64
        }
        return try await playOpusAudio(data)
    }

    /// Stops playback and signals the stream to exit.
    /// stream.continuation.finish(throwing:) is idempotent — no crash if called multiple times.
    func stopPlayback() async {
        guard case .playing = playbackState else {
            Logger.audio.debug("🔊 stopPlayback called but not playing")
            return
        }

        // Signal the stream: causes `for try await` in performPlayback to throw
        // CancellationError. Since the claim and the registration are made together
        // (`beginPlaybackOperation`), a `.playing` state ALWAYS has a continuation to
        // finish here — the pre-#133 gap where this cancelled nothing is gone.
        // The defer in performPlayback will then remove observers and clean up local state.
        playbackStreamContinuation?.continuation.finish(throwing: CancellationError())
        playbackStreamContinuation = nil

        audioPlayer?.pause()
        audioPlayer = nil
        isPlaying = false
        isPlaybackPaused = false
        playbackState = .idle
        playbackEndedAt = .now // a cut clip's last samples are still in the route

        Logger.audio.info("🔊 Stopped playback")
        emitPlaybackEndBreadcrumb(reason: "stopped")
    }

    /// #200 (founder, TF 2026-10-12): a quiz pause HOLDS the clip instead of
    /// stopping it. The player, its item and the stream its caller awaits all
    /// stay alive, so `resumePlayback()` continues from the same sample.
    /// `isPlaying` stays true on purpose: an interruption that arrives while
    /// held still stops the clip (`handleInterruption`), and the owner falls
    /// back to reading it again.
    func pausePlayback() -> Bool {
        guard case .playing = playbackState, let audioPlayer else { return false }
        audioPlayer.pause()
        isPlaybackPaused = true
        Logger.audio.info("⏸️ Playback held")
        return true
    }

    func resumePlayback() -> Bool {
        guard isPlaybackPaused else { return false }
        isPlaybackPaused = false
        guard let operationId = playbackState.playbackId,
              playbackContinuation(for: operationId) != nil,
              let audioPlayer else { return false }
        // A call or another app may have taken the session during the pause.
        do {
            try activateSessionForPlayback()
        } catch {
            Logger.audio.warning("⚠️ Session reactivation before resume failed: \(error, privacy: .public)")
        }
        audioPlayer.play()
        armResumeStallCheck(operationId)
        Logger.audio.info("▶️ Playback resumed")
        return true
    }

    /// The 5 s stall guard of `performPlaybackBody`, again for a resumed clip:
    /// a player that never gets going after the pause must fail the clip (the
    /// question read retries it from the start), never leave its caller
    /// waiting on silence.
    private func armResumeStallCheck(_ operationId: UUID) {
        Task { [weak self] in
            try? await Task.sleep(for: .seconds(5))
            guard let self, !isPlaybackPaused,
                  Self.shouldFailStalledPlayback(
                      isCurrentOperation: playbackContinuation(for: operationId) != nil,
                      playerIsPlaying: audioPlayer?.timeControlStatus == .playing
                  ) else { return }
            Logger.audio.warning("⚠️ Playback timeout - audio failed to resume within 5 seconds")
            playbackContinuation(for: operationId)?.finish(throwing: AudioError.playbackFailed)
        }
    }

    /// Emit a playback_end breadcrumb with duration since playbackStartedAt.
    /// No-op if no start timestamp (e.g. stopPlayback called after natural end).
    private func emitPlaybackEndBreadcrumb(reason: String) {
        guard let start = playbackStartedAt else { return }
        let duration = Date().timeIntervalSince(start)
        playbackStartedAt = nil
        let crumb = Breadcrumb(level: .info, category: "audio.playback_end")
        crumb.message = "AVPlayer playback \(reason)"
        crumb.setData([
            "duration_ms": Int(duration * 1000),
            "reason": reason,
        ])
        SentryBreadcrumb.add(crumb)
    }
}

// MARK: - AVAudioRecorderDelegate

extension AudioService: AVAudioRecorderDelegate {
    nonisolated func audioRecorderDidFinishRecording(_: AVAudioRecorder, successfully _: Bool) {
        Task { @MainActor in
            isRecording = false
        }
    }

    nonisolated func audioRecorderEncodeErrorDidOccur(_: AVAudioRecorder, error: Error?) {
        Task { @MainActor in
            isRecording = false
            Logger.audio.error("❌ Recording error: \(error?.localizedDescription ?? "unknown", privacy: .public)")
        }
    }
}

// MARK: - Error Types

enum AudioError: LocalizedError {
    case noActiveRecording
    case recordingFailed
    case recordingTooShort
    case playbackFailed
    case permissionDenied
    case invalidBase64
    case deviceNotFound

    var errorDescription: String? {
        switch self {
        case .noActiveRecording:
            return String(localized: "No active recording", bundle: .interface, locale: .interface, comment: "Audio error: stop was requested with no recording in progress")
        case .recordingFailed:
            return String(localized: "Recording failed", bundle: .interface, locale: .interface, comment: "Audio error: recording could not be completed")
        case .recordingTooShort:
            return String(localized: "Recording too short or empty", bundle: .interface, locale: .interface, comment: "Audio error: the captured audio was unusable")
        case .playbackFailed:
            return String(localized: "Playback failed", bundle: .interface, locale: .interface, comment: "Audio error: audio could not be played back")
        case .permissionDenied:
            return String(localized: "Microphone permission denied", bundle: .interface, locale: .interface, comment: "Audio error: the user denied microphone access")
        case .invalidBase64:
            return String(localized: "Invalid base64 audio data", bundle: .interface, locale: .interface, comment: "Audio error: the audio payload could not be decoded")
        case .deviceNotFound:
            return String(localized: "Audio device not available", bundle: .interface, locale: .interface, comment: "Audio error: the selected input/output device is gone")
        }
    }
}

// MARK: - Data SubSequence Helper

private extension Data.SubSequence {
    /// Convert Data.SubSequence back to Data
    var asData: Data { Data(self) }
}

// MARK: - Microphone permission at the first question (#188 G7)

enum MicrophonePermissionStatus: Equatable {
    case undetermined
    case granted
    case denied

    /// #240.9: `answer_captured.mic_permission`.
    var analyticsValue: String {
        switch self {
        case .undetermined: "undetermined"
        case .granted: "granted"
        case .denied: "denied"
        }
    }
}
