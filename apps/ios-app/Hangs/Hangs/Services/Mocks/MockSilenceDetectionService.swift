//
//  MockSilenceDetectionService.swift
//  Hangs
//
//  Mock SilenceDetectionService for DEBUG builds (SwiftUI previews, UI-test mode).
//

@preconcurrency import AVFoundation
import Foundation
import os

#if DEBUG
@MainActor
final class MockSilenceDetectionService: SilenceDetectionServiceProtocol {
    // Mirrors the real service's per-acquisition StreamChannel design (dead-
    // voice-commands fix): every make*Stream() call mints a fresh stream, so
    // tests that re-arm consumers exercise the same lifecycle as production.
    private let silenceChannel = StreamChannel<SilenceEvent>()
    private let speechActivityChannel = StreamChannel<SpeechActivityEvent>()
    private let bargeInChannel = StreamChannel<Void>()
    private let commandChannel = StreamChannel<CommandTranscript>()
    private let commandAvailabilityChannel = StreamChannel<VoiceCommandAvailability>()
    private let inputLevelChannel = StreamChannel<InputLevel>()

    func makeSilenceEventStream() -> AsyncStream<SilenceEvent> { silenceChannel.makeStream() }
    func makeSpeechActivityStream() -> AsyncStream<SpeechActivityEvent> { speechActivityChannel.makeStream() }
    func makeBargeInStream() -> AsyncStream<Void> { bargeInChannel.makeStream() }
    func makeCommandTranscriptStream() -> AsyncStream<CommandTranscript> { commandChannel.makeStream() }
    func makeCommandAvailabilityStream() -> AsyncStream<VoiceCommandAvailability> { commandAvailabilityChannel.makeStream() }
    func makeInputLevelStream() -> AsyncStream<InputLevel> { inputLevelChannel.makeStream() }

    /// #185 track A: every `beginAnswerDetection` blip bar, in order — lets a
    /// test prove each recording starts a fresh session with the right bar.
    private(set) var answerDetectionMinSpeechDurations: [TimeInterval] = []
    private(set) var isAnswerDetectionActive = false
    /// What `endAnswerDetection` hands back.
    var answerDetectionReport = AnswerDetectionReport.empty
    /// Defaults to `.quiet` — a live detector that heard nothing — so the 5 s
    /// window ends a silent recording exactly as the existing tests expect;
    /// set another verdict to drive the defer-to-cap path.
    var noSpeechWindowVerdict: NoSpeechWindowVerdict = .quiet

    /// #263.9: how each detection session started (floor carried, lead ignored).
    private(set) var answerDetectionStarts: [(carriesNoiseFloor: Bool, ignoredLeadSecs: TimeInterval)] = []

    func beginAnswerDetection(minSpeechDuration: TimeInterval, carriesNoiseFloor: Bool, ignoredLeadSecs: TimeInterval) {
        answerDetectionMinSpeechDurations.append(minSpeechDuration)
        answerDetectionStarts.append((carriesNoiseFloor, ignoredLeadSecs))
        isAnswerDetectionActive = true
    }

    /// #263.9: the prompt hold, and every call in order.
    private(set) var isHeldForPrompt = false
    private(set) var promptHolds: [Bool] = []
    /// Whether a start now would arm voice processing. `true` by default: with
    /// no engine live, the answer engine starts after the prompt, as before
    /// #263.9; a test sets `false` for a car (A2DP) route.
    var nextStartArmsVoiceProcessing = true

    func holdCaptureForPrompt(_ held: Bool) {
        isHeldForPrompt = held
        promptHolds.append(held)
    }

    func endAnswerDetection() -> AnswerDetectionReport {
        isAnswerDetectionActive = false
        return answerDetectionReport
    }

    func simulateInputLevel(_ level: InputLevel) {
        inputLevelChannel.yield(level)
    }

    /// Defaults to `.ready` so command-listener tests exercise the armed path;
    /// settable so #77 fail-loud tests can drive the unavailable state. Each
    /// assignment pushes to the availability stream (mirrors the real service),
    /// so a test that flips this mid-session drives the view-model's observable
    /// mirror. `didSet` does not fire for the initial `.ready` value.
    var commandAvailability: VoiceCommandAvailability = .ready {
        didSet { commandAvailabilityChannel.yield(commandAvailability) }
    }

    var isListening = false
    var isStartingListening = false
    var ttsPlaybackActive = false

    /// #185 track C: the live engine's voice processing, as the real service
    /// reports it — set on every successful `startListening()` from
    /// `voiceProcessingOnStart` (nil = the policy was never consulted, the
    /// default for tests that don't care), cleared by `stopListening()`.
    private(set) var voiceProcessingStatus: VoiceProcessingStatus?
    var voiceProcessingOnStart: VoiceProcessingStatus?
    /// #208.5: as the real service — a start with this `false` never arms.
    var voiceProcessingAllowed = true

    /// #184 track B: the answer tee. `isAnswerCaptureActive` is what the
    /// recording tests assert where they used to assert `audio.isRecording`.
    private(set) var answerAudioSink: (@Sendable (Data) -> Void)?
    var answerAudioSampleRate: Double = 16000
    var isAnswerCaptureActive: Bool { answerAudioSink != nil }

    func setAnswerAudioSink(_ sink: (@Sendable (Data) -> Void)?) {
        answerAudioSink = sink
    }

    /// Push PCM into the active answer capture as the real tap would.
    func simulateAnswerAudio(_ pcm16: Data) {
        answerAudioSink?(pcm16)
    }

    /// #263.8: the read-out tee, and how often anyone touched it.
    private(set) var readoutAudioSink: (@Sendable (ReadoutAudioChunk) -> Void)?
    private(set) var readoutSinkSetCount = 0
    var isReadoutCaptureActive: Bool { readoutAudioSink != nil }

    func setReadoutAudioSink(_ sink: (@Sendable (ReadoutAudioChunk) -> Void)?) {
        readoutAudioSink = sink
        if sink != nil { readoutSinkSetCount += 1 }
    }

    /// Push raw mic audio into the read-out tee as the real tap would.
    func simulateReadoutAudio(_ chunk: ReadoutAudioChunk) {
        readoutAudioSink?(chunk)
    }
    var startListeningCallCount = 0
    var stopListeningCallCount = 0

    /// Simulate a recognizer/detector setup failure (CARQUIZ-3-class drift, empty
    /// supportedLocales, <iOS 26): `startListening()` leaves the service DOWN so
    /// #77 tests can assert the defensive degrade-to-buttons path (E-fallback).
    var shouldFailSetup = false

    /// Park the NEXT `startListening()` mid-flight (one-shot — cleared as it is
    /// consumed, so the caller's own re-arm isn't parked too).
    ///
    /// WHY the mock needs this at all: the real `startListening()` suspends at
    /// `SpeechAnalyzer.bestAvailableAudioFormat` while `audioEngine` is still nil,
    /// so a `stopListening()` that lands in that window has NOTHING to tear down
    /// and cannot cancel the start — the call resumes and puts the mic live
    /// anyway. Setting `isListening = true` below regardless of an interleaved
    /// `stopListening()` reproduces exactly that, which is what lets a test prove
    /// the `AudioDeviceState` choke point re-validates after it suspends.
    var onStartListeningSuspend: (@MainActor () async -> Void)?

    init() {}

    func startListening() async {
        startListeningCallCount += 1
        if let suspend = onStartListeningSuspend {
            onStartListeningSuspend = nil
            await suspend()
        }
        guard !shouldFailSetup else {
            isListening = false // degrade: setup failed, listener stays down
            return
        }
        isListening = true
        voiceProcessingStatus = voiceProcessingAllowed
            ? voiceProcessingOnStart
            : voiceProcessingOnStart.map {
                VoiceProcessingStatus(mode: .offQuietSession, armed: false, outputPort: $0.outputPort)
            }
    }

    func stopListening() {
        isListening = false
        isHeldForPrompt = false
        voiceProcessingStatus = nil
        stopListeningCallCount += 1
    }

    /// The screen the listener was last told it listens for.
    private(set) var commandScreen: VoiceCommandScreen?

    func setCommandScreen(_ screen: VoiceCommandScreen?) {
        commandScreen = screen
    }

    /// #175: every requested engine, in order — lets a test prove the window
    /// start path asks for the quiz language's engine before listening.
    var commandEngineRequests: [CommandEngineSelection] = []

    func setCommandEngine(_ selection: CommandEngineSelection) async {
        commandEngineRequests.append(selection)
    }

    /// #237: how many times the player turned commands on, and what the
    /// system answers. A grant lands on `availabilityAfterGrant` (`.ready`
    /// by default; `.installingAssets` holds the model download).
    private(set) var enableCommandsCallCount = 0
    var enableCommandsGrants = true
    var availabilityAfterGrant: VoiceCommandAvailability = .ready
    /// Runs while the "system prompt" is up — lets a test look at the quiz then.
    var onEnableCommands: (@MainActor () -> Void)?

    func enableCommands() async -> Bool {
        enableCommandsCallCount += 1
        onEnableCommands?()
        commandAvailability = enableCommandsGrants ? availabilityAfterGrant : .permissionDenied
        return enableCommandsGrants
    }

    func setTTSPlaybackActive(_ active: Bool) {
        ttsPlaybackActive = active
    }

    func simulateSilenceEvent(_ event: SilenceEvent) {
        silenceChannel.yield(event)
        // The real service raises the bar's edges from the same detector.
        switch event {
        case .speechStarted:
            speechActivityChannel.yield(.began(levelDb: -30, noiseFloorDb: -50))
        case .silenceAfterSpeech:
            speechActivityChannel.yield(.paused(speechSecs: 0.6, peakDb: -25))
            speechActivityChannel.yield(.ended)
        }
    }

    /// #208.7: drive the command bar's speech edges alone.
    func simulateSpeechActivity(_ event: SpeechActivityEvent) {
        speechActivityChannel.yield(event)
    }

    /// #208.7: every `suspendSpeechEdges` call, in order.
    private(set) var speechEdgeSuspensions: [Bool] = []

    func suspendSpeechEdges(_ suspended: Bool) {
        speechEdgeSuspensions.append(suspended)
    }

    func simulateBargeIn() {
        bargeInChannel.yield(())
    }

    /// Emit an English transcript to the command listener (77.5). Defaults to a
    /// FINAL result because that is what an existing test means by "the user said
    /// X". Pass `isFinal: false` to drive a volatile hypothesis — the mid-utterance
    /// results the real transcriber now emits so a one-word command fires before
    /// the end-of-speech endpoint (build-33 latency fix).
    func simulateCommandTranscript(_ transcript: String, isFinal: Bool = true) {
        commandChannel.yield(CommandTranscript(text: transcript, isFinal: isFinal))
    }

    func finishCommandTranscripts() {
        commandChannel.finish()
    }

    func finishSilenceEvents() {
        silenceChannel.finish()
    }

    func finishBargeInEvents() {
        bargeInChannel.finish()
    }

    func finishCommandAvailabilityUpdates() {
        commandAvailabilityChannel.finish()
    }
}
#endif
