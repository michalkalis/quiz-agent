//
//  SilenceDetectionService.swift
//  Hangs
//
//  Continuous on-device voice activity detection (since #185 track A the
//  band-limited `EnergyVAD` on the mic tap — Apple's SpeechDetector reports no
//  speech results), plus the command transcriber that feeds voice commands
//  (#77). Since
//  #120 the transcriber is engine-swappable behind CommandTranscriberAdapter
//  (SpeechTranscriber en-US by default; DictationTranscriber en-US/sk-SK as the
//  launch-time comparison engine) — nothing above this service knows which one
//  runs. Emits four per-acquisition streams (see StreamChannel):
//    • silence events        — speechStarted / silenceAfterSpeech (auto-stop).
//    • barge-in events       — speech detected during TTS on an external route.
//    • command transcripts   — text (volatile + final) for VoiceCommandMatcher.
//    • command availability  — fail-loud recognizer readiness updates.
//
//  The AVAudioEngine/SpeechAnalyzer lifecycle lives in the sibling
//  SilenceDetectionService+Engine.swift, the speech state machine and the
//  per-recording detection session in +VAD.swift; this file keeps the state,
//  the protocol, authorization (#105) and asset preparation.
//

// @preconcurrency: AVAudio tap/converter closures are not @Sendable. Without this,
// Swift 6 infers @MainActor isolation for a closure passed from a @MainActor class
// and the runtime isolation check crashes when AVAudio invokes the tap on its
// audio thread (see Sentry CARQUIZ-1). The tap itself now lives in
// SilenceDetectionService+Engine.swift, which carries the same annotation.
@preconcurrency import AVFoundation
import Clocks
import Foundation
import os

// @preconcurrency: same crash class as AVFoundation above — the legacy
// SFSpeechRecognizer.requestAuthorization completion fires on a TCC background
// queue; without this the inferred @MainActor isolation check traps at launch.
@preconcurrency import Speech

// MARK: - Events

/// Events emitted by silence detection (the on-device VAD, see +VAD.swift)
enum SilenceEvent: Sendable, Equatable {
    case speechStarted
    case silenceAfterSpeech(duration: TimeInterval)
}

/// #208.7 (founder, TF 2026-10-16: "from the moment I start saying a command
/// it should show it hears me, then that it's processing"): the command bar's
/// own speech edges. Finer than `SilenceEvent`, which only knows "started" and
/// "the 0.8 s hangover elapsed": the bar must turn to "processing" as soon as
/// the level drops, not a second later. Levels are dBFS of the band-limited
/// meter (`InputLevelMeter`), for the per-utterance log only.
enum SpeechActivityEvent: Sendable, Equatable {
    /// The level held the onset margin above the floor (EnergyVAD, 7 dB / 60 ms).
    case began(levelDb: Float, noiseFloorDb: Float?)
    /// The level fell under the release margin; `speechSecs` is how long the
    /// speech before it lasted, `peakDb` its loudest buffer.
    case paused(speechSecs: TimeInterval, peakDb: Float)
    /// Speech came back before the hangover elapsed (same utterance).
    case resumed
    /// The utterance is over: the hangover elapsed, or it was dropped as a blip.
    case ended
}

/// Fail-loud availability of the on-device English voice-command transcriber
/// (#77 device fix). Every failure that used to be swallowed (missing model
/// assets, `analyzer.start` throw, nil audio format, transcriber stream error)
/// now lands here so the UI/diagnostics can see WHY the app degraded to buttons.
enum VoiceCommandAvailability: Sendable, Equatable {
    /// Not yet determined (prepareAssets hasn't finished).
    case unknown
    /// #237: speech recognition was never asked for. Commands stay off until
    /// the player turns them on (onboarding or the listen bar); nothing asks
    /// on its own.
    case permissionNeeded
    /// #237: speech recognition is denied or restricted; only iOS Settings
    /// can turn commands on now.
    case permissionDenied
    /// en-US model assets are being downloaded/installed.
    case installingAssets
    /// Recognizer assets installed — commands can work.
    case ready
    /// Commands cannot work; the app is button-only. Reason is human-readable.
    case unavailable(reason: String)

    /// #237: commands wait on the speech-recognition permission (never asked,
    /// or refused) — the states only the player can change.
    var awaitsPermission: Bool {
        switch self {
        case .permissionNeeded, .permissionDenied: true
        case .unknown, .installingAssets, .ready, .unavailable: false
        }
    }
}

/// One transcriber result on the command path, carrying its own finality.
///
/// WHY finality travels WITH the text (build-33 field fix, 2026-07-24): the
/// command stream used to be finals-only, but a SpeechTranscriber only finalizes
/// a segment after an end-of-speech endpoint, and each repetition EXTENDS the
/// segment and pushes that endpoint further out. Sentry caught the pathology
/// verbatim — a single final containing "start" seven times, delivered after the
/// listening window had already closed. Volatile hypotheses are now forwarded
/// too so a one-word command can fire while the founder is still speaking; the
/// consumer needs `isFinal` to enforce at-most-one-command-per-utterance so the
/// repeated hypotheses of one utterance cannot double-fire.
struct CommandTranscript: Sendable, Equatable {
    let text: String
    let isFinal: Bool
    /// #184 n-best: the recognizer's other hypotheses for this same audio, best
    /// first, empty on an engine that does not report them. A car-noise final
    /// often ranks a near-miss first and the real command second, so the
    /// consumer retries these when the primary text matches nothing — FINALS
    /// only (a volatile is revisable already; widening it with alternatives
    /// would multiply the false-fire surface).
    let alternatives: [String]

    // `nonisolated`: the bridging task that builds these runs off the main
    // actor, and the module's default isolation would otherwise pin the init.
    nonisolated init(text: String, isFinal: Bool, alternatives: [String] = []) {
        self.text = text
        self.isFinal = isFinal
        self.alternatives = alternatives
    }
}

// MARK: - Protocol

@MainActor
protocol SilenceDetectionServiceProtocol: AnyObject, Sendable {
    // Streams are acquired per consumer via make*Stream() — each call mints a
    // FRESH AsyncStream (see StreamChannel). Never store one stream for the
    // service's lifetime: consumers are re-armed (and their tasks cancelled) on
    // every listening window, and cancelling a `for await` permanently finishes
    // a shared AsyncStream — the dead-voice-commands P0.
    func makeSilenceEventStream() -> AsyncStream<SilenceEvent>
    /// The VAD's speech edges for the command bar's "hearing" / "processing"
    /// cues (TF 2026-10-07, #208.7), on a channel of their own. Separate
    /// because a channel serves ONE consumer (StreamChannel): sharing the
    /// silence channel would let the cue steal auto-stop from an answer.
    func makeSpeechActivityStream() -> AsyncStream<SpeechActivityEvent>
    func makeBargeInStream() -> AsyncStream<Void>

    /// English transcripts from the paired command transcriber (#77, task 77.5),
    /// BOTH volatile hypotheses and finals, each tagged via `CommandTranscript`.
    /// The SpeechDetector VAD requires a paired SpeechTranscriber (CARQUIZ-3);
    /// rather than leave that transcriber idle we re-locale it to English (P2 —
    /// commands are English-only for all users) and surface its results here for
    /// the screen-scoped `VoiceCommandMatcher`. The answer path stays Slovak
    /// ElevenLabs — this stream is command-only and is consumed only inside a
    /// listening window (never during recording).
    func makeCommandTranscriptStream() -> AsyncStream<CommandTranscript>

    /// Current availability of the voice-command recognizer (fail-loud, #77).
    /// `.unavailable` means the app has degraded to the manual button flow.
    var commandAvailability: VoiceCommandAvailability { get }

    /// Availability changes, pushed on EVERY `commandAvailability` mutation.
    /// `commandAvailability` is a plain (non-observable) property, but the en-US
    /// model can finish installing asynchronously long after launch and flip it to
    /// `.ready`; with no signal the "LISTENING FOR COMMANDS" indicator never
    /// appears on the idle Home screen even though commands now work (the "voice
    /// commands don't work" discoverability symptom). The view-model mirrors this
    /// stream into an observable `@Published` so SwiftUI re-renders on every change.
    func makeCommandAvailabilityStream() -> AsyncStream<VoiceCommandAvailability>

    /// #185 track A: the mic level of every tap buffer while the engine runs —
    /// the signal behind a "the mic hears you" ring. No UI consumes it yet.
    func makeInputLevelStream() -> AsyncStream<InputLevel>

    /// #185 track A: one answer recording's detection session. `begin` resets
    /// ALL speech-detection state (noise floor, speech state, silence timer —
    /// nothing from the command window may leak into the answer, H3) and sets
    /// the blip bar (`minSpeechDuration`, lower for multiple choice); `end`
    /// closes it and returns what the detectors saw, for the stop telemetry.
    ///
    /// #263.9: `carriesNoiseFloor` keeps the floor this engine measured before
    /// the recording (the cabin, never the app's own voice: speech edges are
    /// held under a prompt), so an answer begun at once is not calibrated
    /// away. `ignoredLeadSecs` of audio at the start are kept but never judged
    /// (the go-tone sounding through the route).
    func beginAnswerDetection(minSpeechDuration: TimeInterval, carriesNoiseFloor: Bool, ignoredLeadSecs: TimeInterval)
    func endAnswerDetection() -> AnswerDetectionReport

    /// #263.9: hold a running engine under a spoken prompt ("Answer.", the
    /// retry line) so the answer can start the moment it ends. Held, the tap
    /// feeds the command transcriber nothing (the app never transcribes its
    /// own voice, #119/#149), the speech detector raises no edge and keeps the
    /// floor it had, and nothing is kept unless an answer sink is set. Works on
    /// an engine still starting; `stopListening()` ends it.
    func holdCaptureForPrompt(_ held: Bool)
    var isHeldForPrompt: Bool { get }

    /// #263.9: whether an engine started now would arm voice processing (the
    /// route policy and `voiceProcessingAllowed`). Arming switches the session
    /// to `.voiceChat` (VoiceProcessingPolicy), so an engine that would arm it
    /// is never started under a playing prompt.
    var nextStartArmsVoiceProcessing: Bool { get }

    /// Whether the 5 s no-speech window may end the recording in progress —
    /// only when a detector demonstrably works and heard nothing (#185).
    var noSpeechWindowVerdict: NoSpeechWindowVerdict { get }

    func startListening() async
    func stopListening()

    /// The command screen the next (or the live) window listens for, so the
    /// recognizer is biased toward that screen's commands only. `nil` = no
    /// window: the whole grammar.
    func setCommandScreen(_ screen: VoiceCommandScreen?)

    /// #175: make the command recognizer match the quiz language. No-op when
    /// it already does; deferred (retried at the next window) while a
    /// listening window is open. Called before every window start. Never
    /// raises the speech-recognition prompt (#237).
    func setCommandEngine(_ selection: CommandEngineSelection) async

    /// #237: the player asked for voice commands. Raises the system
    /// speech-recognition prompt only while it was never answered, and returns
    /// whether recognition is allowed. Allowed starts preparing the on-device
    /// model without waiting for it (`commandAvailability` reports
    /// `.installingAssets` → `.ready`); refused lands in `.permissionDenied`.
    func enableCommands() async -> Bool

    /// Signal whether TTS is currently playing (enables barge-in detection).
    func setTTSPlaybackActive(_ active: Bool)

    /// #208.7: while the question is read with the listener kept up, the
    /// detector must not take the app's own voice for speech — an echo would
    /// hold it "speaking" through the read and the driver's first word after
    /// it would raise no edge. Suspended, levels are still metered but no
    /// edge is raised and the noise floor stays the cabin's; resuming starts
    /// from silence. No effect on an answer recording.
    func suspendSpeechEdges(_ suspended: Bool)

    /// #184 track B: the shared mic engine doubles as the ANSWER recorder. The
    /// batch answer path needs to know whether an engine is live (or coming up)
    /// before it arms a capture, because a start that never happened means no
    /// audio will ever arrive.
    var isListening: Bool { get }
    var isStartingListening: Bool { get }

    /// #185 track C: the live engine's voice processing (the policy's mode,
    /// whether the input node armed it, the output it was decided on), `nil`
    /// while no engine runs. Recording metadata and route-change handling
    /// read it.
    var voiceProcessingStatus: VoiceProcessingStatus? { get }

    /// #208.5: whether the next engine start may arm voice processing at all.
    /// `false` under the quiet Home / set-end session, `true` under the quiz
    /// session; the route policy still decides within the quiz. Read once per
    /// engine start.
    var voiceProcessingAllowed: Bool { get set }

    /// Sample rate of the 16-bit mono PCM the answer sink receives (the
    /// analyzer format: 16 kHz, or 8 kHz on a narrowband Bluetooth route).
    var answerAudioSampleRate: Double { get }

    /// Tee the tap's post-voice-processing samples into `sink` (called on the
    /// audio thread) while an answer is being recorded; `nil` stops the tee.
    /// One engine, one tap: the VAD and the recording see the SAME audio, and
    /// no second mic client (#64/#77 two-engine class) ever opens.
    func setAnswerAudioSink(_ sink: (@Sendable (Data) -> Void)?)

    /// #263.8 (read-out diagnostic): tee the tap's RAW buffers (the input
    /// node's native rate, before the analyzer conversion) into `sink`, on
    /// the audio thread; `nil` stops it. Same engine, same tap: no second mic
    /// client. Used only while the app reads aloud over a held engine.
    func setReadoutAudioSink(_ sink: (@Sendable (ReadoutAudioChunk) -> Void)?)
}

extension SilenceDetectionServiceProtocol {
    /// #263.9: voice processing is armed on the live engine, or an engine
    /// started now would arm it. Arming switches the session to `.voiceChat`,
    /// so no engine is ever held or started under app speech on such a route
    /// (the "Answer." line, #263.8's read-out recording).
    var voiceProcessingRouteNow: Bool {
        let live = voiceProcessingStatus.map { $0.armed || $0.mode.armsVoiceProcessing } ?? false
        return live || nextStartArmsVoiceProcessing
    }

    /// A detection session that measures its own floor and judges every buffer.
    func beginAnswerDetection(minSpeechDuration: TimeInterval) {
        beginAnswerDetection(minSpeechDuration: minSpeechDuration, carriesNoiseFloor: false, ignoredLeadSecs: 0)
    }
}

// MARK: - Implementation

@MainActor
final class SilenceDetectionService: SilenceDetectionServiceProtocol {
    // Per-acquisition stream channels (dead-voice-commands fix): each consumer
    // re-arm gets a fresh AsyncStream, so cancelling a replaced consumer can
    // never starve the current one. See StreamChannel.swift for the invariant.
    let silenceChannel = StreamChannel<SilenceEvent>()
    let speechActivityChannel = StreamChannel<SpeechActivityEvent>()
    let bargeInChannel = StreamChannel<Void>()
    let commandChannel = StreamChannel<CommandTranscript>()
    private let commandAvailabilityChannel = StreamChannel<VoiceCommandAvailability>()
    let inputLevelChannel = StreamChannel<InputLevel>()

    func makeSilenceEventStream() -> AsyncStream<SilenceEvent> { silenceChannel.makeStream() }
    func makeSpeechActivityStream() -> AsyncStream<SpeechActivityEvent> { speechActivityChannel.makeStream() }
    func makeBargeInStream() -> AsyncStream<Void> { bargeInChannel.makeStream() }
    func makeCommandTranscriptStream() -> AsyncStream<CommandTranscript> {
        let stream = commandChannel.makeStream()
        redeliverDrainedFinal() // +Drain: a final the last teardown finished
        return stream
    }

    func makeCommandAvailabilityStream() -> AsyncStream<VoiceCommandAvailability> { commandAvailabilityChannel.makeStream() }
    func makeInputLevelStream() -> AsyncStream<InputLevel> { inputLevelChannel.makeStream() }

    // Engine/analyzer state. Internal rather than `private` (like `commandChannel`
    // above) because the engine lifecycle lives in the sibling
    // SilenceDetectionService+Engine.swift: `private` is file-scoped and would not
    // reach an extension in another file.
    var audioEngine: AVAudioEngine?
    var analyzer: SpeechAnalyzer?
    /// The command screen the recognizer is biased for (`setCommandScreen`),
    /// and the list the live analyzer last received, so an unchanged screen
    /// costs no `setContext` call.
    var commandScreen: VoiceCommandScreen?
    var appliedContextualStrings: [String]?
    var analyzerTask: Task<Void, Never>?
    var detectionTask: Task<Void, Never>?
    var transcriptionTask: Task<Void, Never>?
    var inputContinuation: AsyncStream<AnalyzerInput>.Continuation?
    /// The listening window results belong to (+Drain): bumped at every start
    /// and stop, so a result of a window already torn down is told apart.
    var listeningWindow = 0
    /// A stopped window's analyzer finishing what it already heard (+Drain),
    /// its last final, and that final kept for the next window on the same
    /// screen.
    var drainTask: Task<Void, Never>?
    /// The live analyzer has started on this window's audio; one that never
    /// did has nothing to finalize and is cancelled as before.
    var analyzerStarted = false
    var drainedFinal: CommandTranscript?
    var pendingDrainedFinal: DrainedFinal?
    /// #185: the tap's per-buffer levels, drained on the main actor into the VAD.
    var levelTask: Task<Void, Never>?
    var levelContinuation: AsyncStream<InputLevelSample>.Continuation?
    /// #189 P8 (telemetry only): the listening window's engine-configuration
    /// and interruption observers (see +Telemetry).
    var engineEventObservers: [NSObjectProtocol] = []

    /// Whether a `startListening()` is between its entry guard and its return
    /// (#133 audit 1c). `audioEngine` cannot express this: it stays nil across
    /// every suspension in the first half of `startListening()` (the analyzer is
    /// built first, the engine only after the input format settles), so a second
    /// caller landing in that window passed the `audioEngine == nil` guard and
    /// built a SECOND analyzer/engine/tap — each property then kept whichever
    /// call wrote last and teardown orphaned the other one (the #64 two-engine
    /// crash config). Set/cleared by `startListening()` only.
    var startInFlight = false

    var isListening: Bool { audioEngine != nil }
    var isStartingListening: Bool { startInFlight }

    /// #185 track C — see the protocol. Written by the +Engine lifecycle.
    var voiceProcessingStatus: VoiceProcessingStatus?

    /// #208.5 — see the protocol.
    var voiceProcessingAllowed = true

    /// #184 track B — see the protocol. Set when the tap is installed.
    var answerAudioSampleRate: Double = 16000

    /// The answer tee (#184). Lock-held so the audio-thread tap can read it
    /// without an actor hop; written only via `setAnswerAudioSink`.
    let answerAudioSink = OSAllocatedUnfairLock<(@Sendable (Data) -> Void)?>(initialState: nil)

    func setAnswerAudioSink(_ sink: (@Sendable (Data) -> Void)?) {
        answerAudioSink.withLock { $0 = sink }
    }

    /// #263.8: the read-out tee — see the protocol.
    let readoutAudioSink = OSAllocatedUnfairLock<(@Sendable (ReadoutAudioChunk) -> Void)?>(initialState: nil)

    func setReadoutAudioSink(_ sink: (@Sendable (ReadoutAudioChunk) -> Void)?) {
        readoutAudioSink.withLock { $0 = sink }
    }

    /// #263.9: the tap's analyzer gate (`holdCaptureForPrompt`), lock-held
    /// like the sink so the audio thread reads it without an actor hop.
    let analyzerInputHeld = OSAllocatedUnfairLock(initialState: false)

    var isHeldForPrompt: Bool { analyzerInputHeld.withLock { $0 } }

    func holdCaptureForPrompt(_ held: Bool) {
        analyzerInputHeld.withLock { $0 = held }
        suspendSpeechEdges(held)
    }

    var nextStartArmsVoiceProcessing: Bool {
        voiceProcessingAllowed && VoiceProcessingPolicy.currentMode().armsVoiceProcessing
    }

    /// The engine seam (#120): constructs, configures and normalizes the
    /// concrete transcriber. Follows the quiz language (#175) — swapped only
    /// between listening windows by `setCommandEngine`; everything below reads
    /// capabilities off it instead of naming an engine. Internal (not
    /// `private(set)`) only because the writer lives in the +Assets extension.
    var transcriberEngine: CommandTranscriberAdapter

    /// Segment-scoped sampling flag for the "voice transcriber result" log —
    /// first volatile of each segment plus every final (see
    /// `handleEngineTranscript`). Reset per listening window.
    var loggedVolatileThisSegment = false

    /// When the VAD last opened an utterance (idle → speechActive) with no
    /// transcriber result seen yet — the anchor for the FIRST-HYPOTHESIS LATENCY
    /// metric (#120). This is the number the engine comparison turns on: #119
    /// showed a recognizer that answers after the command window closes is
    /// useless no matter how accurate. Consumed (once) by the first transcript
    /// of the utterance; cleared on teardown so a stale anchor can never span
    /// windows.
    var pendingFirstHypothesisSince: AnyClock<Duration>.Instant?

    var isTTSPlaybackActive = false

    /// #208.7 — see `suspendSpeechEdges`. `lastLevelDb` / `utterancePeakDb`
    /// feed the `SpeechActivityEvent` levels.
    var speechEdgesSuspended = false
    var lastLevelDb: Float = -160
    var utterancePeakDb: Float = -160

    // MARK: Speech detection (#185 track A — the logic lives in +VAD.swift)

    /// The band-limited level detector fed by the tap.
    var energyVAD = EnergyVAD()
    /// Each detector's current opinion; speech is active when EITHER says so.
    var energySpeaking = false
    var speechDetectorSpeaking = false
    /// Whether this window's analyzer has a SpeechDetector paired
    /// (`VADTuning.commandGateSensitivity`) — its result count is reported
    /// only then.
    var speechDetectorPaired = false
    /// When the last level buffer arrived — a detector with no recent audio is
    /// not "hearing silence", it is not hearing anything.
    var lastLevelAt: AnyClock<Duration>.Instant?
    /// The clock-driven silence check (#185): fires at the hangover deadline
    /// even when no detector event arrives to re-evaluate the silence.
    var silenceCheckTask: Task<Void, Never>?
    /// The answer recording in progress, if any (`beginAnswerDetection`).
    var answerSession: AnswerDetectionSession?

    // MARK: Neural speech detection (#204 track 204.3 — +NeuralVAD.swift)

    /// The bundled Silero model, loaded once by the first window that asks
    /// for it; `neuralVADLoadFailed` keeps a broken model from being retried
    /// every window.
    var sileroVAD: SileroVAD?
    var neuralVADLoadFailed = false
    /// Whether this listening window started with `neuralVADEnabled`, and
    /// whether the model actually runs on its tap.
    var neuralVADRequested = false
    var neuralVADActive = false
    var neuralGate = NeuralVADGate()
    var neuralSpeaking = false
    /// The `SileroVAD` epoch of the last reset — scores from before it are
    /// stale (`currentProbability`).
    var neuralEpoch = 0

    /// Fail-loud command availability (#77). Written by `prepareAssets()` and by
    /// every failure path that previously swallowed its error silently. Each
    /// mutation is pushed to `commandAvailabilityUpdates` so an observer (the
    /// view-model's `@Published` mirror) re-renders reactively (#96 S2). `didSet`
    /// does not fire for the initializer's value — observers see changes only.
    /// Setter is internal (not `private(set)`) because the writers live in the
    /// sibling-file extensions (+Assets, +Engine) and `private` is file-scoped.
    var commandAvailability: VoiceCommandAvailability = .unknown {
        didSet { commandAvailabilityChannel.yield(commandAvailability) }
    }

    /// Whether the DEVICE-level pre-conditions hold: permission granted and the
    /// selected engine's model assets installed. Set once by `prepareAssets()`.
    /// Separate from `commandAvailability`, which conflated a durable device
    /// capability with a per-window one — see `recoverAvailabilityForLiveWindow`.
    var assetsPrepared = false

    enum State {
        case idle
        /// Speech is active; `since` marks when the utterance began so the
        /// min-speech-duration blip guard (77.11) can measure it.
        case speechActive(since: AnyClock<Duration>.Instant)
        /// Silence is accumulating after an utterance. `speechStart` is carried
        /// so the blip guard knows how long the preceding speech lasted.
        case silenceAccumulating(speechStart: AnyClock<Duration>.Instant, since: AnyClock<Duration>.Instant)
    }

    var state: State = .idle

    let clock: AnyClock<Duration>

    /// Requests speech-recognition authorization and returns the resulting
    /// status. Defaults to the real `SFSpeechRecognizer` dialog; tests inject
    /// a stub so the decision logic can run without the system prompt (#105).
    /// Internal, not `private` — consumed by the +Assets sibling-file extension.
    /// #237: called ONLY from `enableCommands()`, i.e. after the player asked.
    let authorizationProvider: () async -> SFSpeechRecognizerAuthorizationStatus

    /// #237: the current speech-recognition status, read without prompting.
    /// Launch, a language switch and every listening window read this one.
    let authorizationStatusProvider: () -> SFSpeechRecognizerAuthorizationStatus

    /// #237: the model preparation `enableCommands()` started, so a second tap
    /// while it runs does not start a second download.
    var assetPreparationTask: Task<Void, Never>?

    init(
        clock: AnyClock<Duration> = .continuous,
        authorizationProvider: (() async -> SFSpeechRecognizerAuthorizationStatus)? = nil,
        authorizationStatusProvider: (() -> SFSpeechRecognizerAuthorizationStatus)? = nil,
        engine: CommandTranscriberAdapter? = nil,
        selection: CommandEngineSelection = .speechEnglish
    ) {
        self.clock = clock
        self.authorizationProvider = authorizationProvider ?? Self.requestSystemAuthorization
        self.authorizationStatusProvider = authorizationStatusProvider ?? { SFSpeechRecognizer.authorizationStatus() }
        let resolvedEngine = engine ?? selection.makeAdapter()
        transcriberEngine = resolvedEngine
        // Stamp the process-wide engine/locale telemetry tags (#120): every
        // `.voice`-category SentryLog event — including the ones emitted ABOVE
        // this service, which must not know the engine — carries them, so a
        // Sentry query can slice recall/precision/latency by engine.
        VoiceTelemetryContext.set(
            engine: resolvedEngine.engineTag, locale: resolvedEngine.locale.identifier
        )
    }

    deinit {
        silenceChannel.finish()
        speechActivityChannel.finish()
        bargeInChannel.finish()
        commandChannel.finish()
        commandAvailabilityChannel.finish()
        inputLevelChannel.finish()
    }

    // MARK: - Authorization + assets

    //
    // prepareCommandsIfAuthorized() / enableCommands() / prepareAssets() /
    // markCommandsUnavailable() — the #105/#237 permission flow and the
    // #77/#120 engine-asset preparation — live in SilenceDetectionService+Assets.swift.

    // MARK: - Lifecycle

    //
    // startListening() / stopListening() — the AVAudioEngine + SpeechAnalyzer
    // lifecycle — live in SilenceDetectionService+Engine.swift.

    func setTTSPlaybackActive(_ active: Bool) {
        isTTSPlaybackActive = active
    }

    // MARK: - Result Handling

    //
    // handleSpeechDetectorResult() / handleInputLevel() — the speech state
    // machine, the clock-driven silence check and the per-recording detection
    // session — live in SilenceDetectionService+VAD.swift.
}
