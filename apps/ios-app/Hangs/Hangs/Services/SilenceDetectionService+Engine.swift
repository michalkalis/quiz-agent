//
//  SilenceDetectionService+Engine.swift
//  Hangs
//
//  The AVAudioEngine + SpeechAnalyzer lifecycle for SilenceDetectionService:
//  the command transcriber from the engine adapter (#120 — SpeechTranscriber
//  or DictationTranscriber, chosen at launch), optionally gated by a paired
//  SpeechDetector (#185: off by default, `VADTuning.commandGateSensitivity`),
//  starting the engine, consuming the result streams and the tap's levels,
//  and tearing it all down. Split out of SilenceDetectionService.swift (past
//  the ~300-line cap); the VAD state machine lives in +VAD.swift,
//  authorization (#105) and asset preparation in the main file and +Assets,
//  the per-engine transcriber configuration lives in
//  CommandTranscriberAdapter.swift, and the mic side (voice processing + the
//  input tap) is in SilenceDetectionService+InputTap.swift.
//

// @preconcurrency: AVAudio tap/converter closures are not @Sendable. Without
// this, Swift 6 infers @MainActor isolation for a closure passed from a
// @MainActor class and the runtime isolation check crashes when AVAudio invokes
// the tap on its audio thread (see Sentry CARQUIZ-1).
@preconcurrency import AVFoundation
import Foundation
import os
import Speech

extension SilenceDetectionService {
    // MARK: - Lifecycle

    func startListening() async {
        // SINGLE-FLIGHT (#133 audit 1c): `audioEngine == nil` alone is NOT a
        // concurrency check. `audioEngine` is only assigned below the format
        // settle, so it is still nil across every suspension above it
        // (`analyzer.setContext`, `bestAvailableAudioFormat`, the settle retry
        // loop) — a second @MainActor caller entering there passed the same
        // guard and built a second analyzer/engine/tap/task set. Each property
        // then kept whichever call wrote last, and teardown orphaned the other
        // call's still-running engine: the #64 two-engine crash config the
        // pre-`.start()` identity check below (#100.4) only covers for the
        // LATER settle window. Concurrent entry is reachable — see
        // `AudioDeviceState.startSilenceDetectionListening`.
        guard Self.shouldBeginStart(startInFlight: startInFlight, audioEngine: audioEngine) else {
            // Only the re-entrant case is worth a line: "already listening" is a
            // documented no-op every choke-point caller relies on.
            if startInFlight {
                Logger.voice.warning("🔇 SilenceDetection: startListening re-entered while a start was in flight — ignored (#133 1c)")
            }
            return
        }
        startInFlight = true
        defer { startInFlight = false }

        // A stopped window's analyzer may still be finalizing (+Drain,
        // bounded by `drainBudget`): never run two analyses at once — the
        // system limits simultaneous analyses and would fail the new one.
        if let drainTask { await drainTask.value }
        listeningWindow += 1
        let window = listeningWindow

        resetSpeechDetection()
        loggedVolatileThisSegment = false

        // The transcriber is the command listener (#77, task 77.5). Which
        // engine and locale, and why its reporting options look the way they do,
        // is the adapter's business (CommandTranscriberAdapter.swift — the #119
        // `.fastResults` measurement rationale lives with the SpeechTranscriber
        // adapter config it justifies). This file only wires modules together.
        //
        // #185 track A: no SpeechDetector by default. Its results never report
        // speech (Apple: error handling only), and paired it only gates what the
        // transcriber hears — commands had to be shouted in the car. Speech is
        // detected on the tap instead (EnergyVAD, +VAD.swift). A SpeechDetector
        // needs a transcriber beside it (CARQUIZ-3); a transcriber alone is fine.
        //
        // #237: without the speech-recognition permission no transcriber is
        // built — it could not hear a command, and a failing analyzer would
        // overwrite the permission state the listen bar's "Turn on" button
        // reads. The engine then runs answer-only: the tap still feeds the
        // answer recording and the speech detection (EnergyVAD / neural VAD),
        // neither of which ever depended on the recognizer.
        let runsTranscriber = Self.runsCommandTranscriber(authorizationStatusProvider())
        speechDetectorPaired = false
        var session: CommandTranscriberSession?
        var detector: SpeechDetector?
        var analyzer: SpeechAnalyzer?
        let analyzerFormat: AVAudioFormat
        if runsTranscriber {
            let transcriberSession = transcriberEngine.makeSession()
            let speechDetector = Self.makeSpeechDetector()
            speechDetectorPaired = speechDetector != nil
            let modules: [any SpeechModule] = [transcriberSession.module] + (speechDetector.map { [$0] } ?? [])

            let speechAnalyzer = SpeechAnalyzer(modules: modules, options: Self.analyzerOptions)
            self.analyzer = speechAnalyzer

            // Vocabulary biasing (#120): fed ONLY to an engine that declares the
            // capability — DictationTranscriber honors contextual strings,
            // SpeechTranscriber ignores them (adapter returns nil; no call at all).
            // Only the words that are commands on the window's screen.
            appliedContextualStrings = nil
            if let vocabulary = transcriberEngine.contextualStrings(on: commandScreen) {
                appliedContextualStrings = vocabulary
                await Self.applyContextualStrings(vocabulary, to: speechAnalyzer)
            }

            guard let bestFormat = await SpeechAnalyzer.bestAvailableAudioFormat(
                compatibleWith: modules
            ) else {
                markCommandsUnavailable(reason: "No compatible audio format for SpeechAnalyzer")
                return
            }
            session = transcriberSession
            detector = speechDetector
            analyzer = speechAnalyzer
            analyzerFormat = bestFormat
        } else {
            analyzerFormat = Self.answerOnlyFormat
        }

        let (inputSequence, continuation) = AsyncStream<AnalyzerInput>.makeStream()
        inputContinuation = continuation

        // Fail loud (#77): a swallowed throw here was the silent death of both
        // VAD and voice commands on device. Cancellation (normal teardown via
        // stopListening) is not a failure. Started BEFORE the engine so the
        // model loads (`prepareToAnalyze`, Apple's "preheat") while the mic
        // settles — up to seconds on Bluetooth — instead of on the first
        // buffer; the audio captured meanwhile waits in the input stream.
        analyzerStarted = false
        if let analyzer {
            analyzerTask = Task { [weak self] in
                do {
                    try await analyzer.prepareToAnalyze(in: analyzerFormat)
                } catch {
                    if Task.isCancelled { return }
                    SentryLog.warn("analyzer preheat failed", category: .voice, attributes: ["error": error.localizedDescription])
                }
                do {
                    try Task.checkCancellation()
                    try await analyzer.start(inputSequence: inputSequence)
                    if self?.listeningWindow == window { self?.analyzerStarted = true }
                } catch is CancellationError {
                    // normal stopListening() teardown
                } catch {
                    self?.markCommandsUnavailable(reason: "SpeechAnalyzer start failed: \(error.localizedDescription)")
                }
            }
        } else {
            // #237 answer-only engine: nobody reads the analyzer input, so it
            // must not buffer the whole window's audio.
            continuation.finish()
        }

        // #204: before the engine exists, like the other suspensions above.
        let neuralVAD = await neuralVADForWindow()
        neuralVADActive = neuralVAD != nil

        let engine = AVAudioEngine()
        audioEngine = engine
        observeEngineEvents(engine) // #189 P8 telemetry (+Telemetry)

        let inputNode = engine.inputNode
        // #184 track A: voice processing (AEC/NS/AGC) BEFORE the format is read
        // or the tap installed — see VoiceProcessingPolicy for why it is back
        // after #173, why it must be on every engine or none, and why (#185 C)
        // the output route decides whether it is armed at all.
        // #208.5: never under the quiet Home session (call volume at launch).
        let voiceProcessing = VoiceProcessingPolicy.arm(
            inputNode,
            mode: voiceProcessingAllowed ? VoiceProcessingPolicy.currentMode() : .offQuietSession
        )
        voiceProcessingStatus = voiceProcessing
        var inputFormat = inputNode.outputFormat(forBus: 0)

        // Real devices (esp. Bluetooth) can return 0 Hz / 0 channels right after
        // AVPlayer playback — retry to let the hardware settle.
        //
        // WHY the budget is seconds, not 600 ms (field fix, 2026-07-26): the FIRST
        // window of every cold launch armed ~1 s after `AppState` activated the
        // session and hit 0 Hz on all five of the founder's launches in Sentry,
        // while the next window on the same device started cleanly — 3 × 200 ms is
        // simply shorter than a cold audio stack takes to come up. The attempt
        // count rides on the telemetry below so the real settle time stops being a
        // guess.
        var settleAttempts = 0
        if inputFormat.sampleRate <= 0 || inputFormat.channelCount <= 0 {
            for attempt in 1 ... 12 {
                settleAttempts = attempt
                try? await Task.sleep(for: .milliseconds(250))
                try? AVAudioSession.sharedInstance().setActive(true)
                inputFormat = inputNode.outputFormat(forBus: 0)
                if inputFormat.sampleRate > 0, inputFormat.channelCount > 0 { break }
                Logger.voice.warning("🔇 SilenceDetection: format retry \(attempt, privacy: .public) — still \(inputFormat.sampleRate, privacy: .public)Hz, \(inputFormat.channelCount, privacy: .public)ch")
            }
            guard inputFormat.sampleRate > 0, inputFormat.channelCount > 0 else {
                // #105: was console-only (Logger.voice.error), invisible to
                // Sentry and the Settings Status row — fail loud like the
                // other command-listener failure branches.
                markCommandsUnavailable(
                    reason: "Command listener: invalid input format (after \(settleAttempts) settle retries)"
                )
                cleanupAfterStartFailure()
                return
            }
            SentryLog.warn(
                "command mic settled late",
                category: .voice,
                attributes: ["settleAttempts": settleAttempts, "inputHz": inputFormat.sampleRate]
            )
        }

        // #185: the tap measures every buffer's level for the energy VAD; the
        // main actor drains them in order (audio time drives the detector).
        let (levelSequence, levels) = AsyncStream<InputLevelSample>.makeStream(
            bufferingPolicy: .bufferingNewest(256)
        )
        levelContinuation = levels
        levelTask = Task { [weak self] in
            for await sample in levelSequence {
                guard let self, !Task.isCancelled else { break }
                self.handleInputLevel(sample)
            }
        }

        answerAudioSampleRate = analyzerFormat.sampleRate
        installInputTap(
            on: inputNode, format: inputFormat, analyzerFormat: analyzerFormat,
            continuation: continuation, levels: levels, answerSink: answerAudioSink,
            readoutSink: readoutAudioSink, analyzerHold: analyzerInputHeld, neuralVAD: neuralVAD
        )

        // NOTE: SpeechDetector delivers results on its own queue; route back to
        // @MainActor before touching our state.
        if let detector {
            detectionTask = Task { [weak self] in
                do {
                    for try await result in detector.results {
                        guard let self, !Task.isCancelled else { break }
                        let speechDetected = result.speechDetected
                        await MainActor.run { [weak self] in
                            self?.handleSpeechDetectorResult(speechDetected: speechDetected)
                        }
                    }
                } catch {
                    Logger.voice.error("🔇 SilenceDetection error: \(error, privacy: .public)")
                }
            }
        }

        // Command listener (77.5): consume the adapter-normalized transcripts —
        // volatile hypotheses AND finals, each tagged — and hand them to the
        // view-model's screen-scoped matcher. Defensive (E-fallback): any throw
        // from the transcriber stream flips `commandAvailability` (fail-loud,
        // #77) and ends the loop — VAD is unaffected and the app degrades to the
        // manual mic-button/tap flow rather than crashing.
        if let session {
            transcriptionTask = Task { [weak self] in
                do {
                    for try await transcript in session.transcripts {
                        guard let self, !Task.isCancelled else { break }
                        guard !transcript.text.isEmpty else { continue }
                        await MainActor.run { [weak self] in
                            self?.handleEngineTranscript(transcript, window: window)
                        }
                    }
                } catch is CancellationError {
                    // normal stopListening() teardown
                } catch {
                    await MainActor.run { [weak self] in
                        self?.markCommandsUnavailable(reason: "Command transcriber failed: \(error.localizedDescription)")
                    }
                }
            }
        }

        // Give the analyzer task a beat to wire its internal queue up before
        // buffers start flowing from the engine tap.
        try? await Task.sleep(for: .milliseconds(50))

        // #100.4: a stopListening() (or a superseding startListening()) racing this
        // sleep nils/replaces self.audioEngine. Starting the stale local `engine`
        // anyway would orphan a running engine stopListening() can never reach
        // again — the #64 two-engine crash config. stopListening() already tore
        // down this engine's tap/state if it ran, so bailing here is enough.
        guard Self.shouldStartEngine(engine, tracking: audioEngine) else {
            Logger.voice.warning("🔇 SilenceDetection: startListening superseded during startup settle window, not starting engine")
            return
        }

        do {
            try engine.start()
        } catch {
            // #105: was console-only (Logger.voice.error), invisible to Sentry
            // and the Settings Status row — fail loud like the other
            // command-listener failure branches. #173 removed the one-shot
            // retry that used to sit here: it only ever rescued starts that
            // arming VPIO had broken, and VPIO is no longer armed at all.
            markCommandsUnavailable(
                reason: "Command listener: engine start failed (\(error.localizedDescription))"
            )
            cleanupAfterStartFailure()
            return
        }

        Logger.voice.info("🔇 SilenceDetection: listening started")

        recoverAvailabilityForLiveWindow()

        // Once-per-window proof of WHICH audio path we actually got. Blind spot the
        // build-33 field data could not close: the compatible analyzer formats are
        // [8000, 16000] Hz, so a Bluetooth HFP route at 8 kHz is silently ACCEPTED
        // and degrades recognition quietly, and we have never confirmed which mic
        // the founder's car actually uses. Engine + locale tags ride on every
        // voice event via VoiceTelemetryContext (#120).
        SentryLog.info(
            "voice command listener started",
            category: .voice,
            attributes: [
                "inputPort": VoiceProcessingPolicy.currentInputPort(),
                "outputPort": VoiceProcessingPolicy.currentOutputPort(),
                "inputHz": inputFormat.sampleRate,
                "voiceProcessing": voiceProcessing.armed,
                "vpMode": voiceProcessing.mode.rawValue,
                "sessionMode": VoiceProcessingPolicy.modeName(AVAudioSession.sharedInstance().mode),
                "speechDetector": VADTuning.commandGateSensitivity?.rawValue ?? "off",
                "transcriber": runsTranscriber, // #237: false = answer-only (no permission)
            ]
        )
    }

    /// #237: whether a listening window builds the command transcriber at all.
    /// Pure, like `shouldStartEngine`: the engine cannot run headlessly, so
    /// the rule that keeps answers independent of the permission is tested
    /// here.
    nonisolated static func runsCommandTranscriber(_ status: SFSpeechRecognizerAuthorizationStatus) -> Bool {
        status == .authorized
    }

    /// #237: the tap's target format when no transcriber runs (no
    /// speech-recognition permission) — 16 kHz mono 16-bit, what the
    /// transcriber itself asks for on a wideband route, and the rate the
    /// answer upload and the neural VAD expect.
    nonisolated static let answerOnlyFormat = AVAudioFormat(
        commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: false
    )!

    func setCommandScreen(_ screen: VoiceCommandScreen?) {
        commandScreen = screen
        // A live analyzer is re-biased in place — Apple documents no
        // restriction on `setContext` mid-analysis, unconfirmed on device; a
        // rejection only logs. One not built yet reads `commandScreen`.
        guard let analyzer,
              let vocabulary = transcriberEngine.contextualStrings(on: screen),
              vocabulary != appliedContextualStrings else { return }
        appliedContextualStrings = vocabulary
        Task { await Self.applyContextualStrings(vocabulary, to: analyzer) }
    }

    /// Vocabulary biasing (#120). Failure is non-fatal: an unbiased
    /// recognizer still recognizes, so log and continue rather than degrade
    /// to buttons.
    private static func applyContextualStrings(_ vocabulary: [String], to analyzer: SpeechAnalyzer) async {
        let context = AnalysisContext()
        context.contextualStrings = [.general: vocabulary]
        do {
            try await analyzer.setContext(context)
        } catch {
            SentryLog.warn(
                "contextual strings rejected",
                category: .voice,
                attributes: ["error": error.localizedDescription, "count": vocabulary.count]
            )
        }
    }

    /// Keep the recognizer's models loaded for the next window's analyzer
    /// (Apple: `.lingering` keeps them "for a time so that they can be reused
    /// by another compatible analyzer session") instead of reloading them
    /// after every question read. The analyzer itself stays per window: one
    /// kept across the read would need a different lifecycle (see the PR).
    nonisolated static var analyzerOptions: SpeechAnalyzer.Options {
        SpeechAnalyzer.Options(priority: .userInitiated, modelRetention: .lingering)
    }

    /// The optional command-gate SpeechDetector (`VADTuning.commandGateSensitivity`).
    private static func makeSpeechDetector() -> SpeechDetector? {
        guard let sensitivity = VADTuning.commandGateSensitivity else { return nil }
        let level: SpeechDetector.SensitivityLevel = switch sensitivity {
        case .low: .low
        case .medium: .medium
        case .high: .high
        }
        return SpeechDetector(detectionOptions: .init(sensitivityLevel: level), reportResults: true)
    }

    /// One adapter-normalized transcriber result on the command path: sampled
    /// telemetry, the first-hypothesis latency measurement (#120), and the yield
    /// into the consumer channel.
    ///
    /// SAMPLING: first volatile of each segment plus every final. Volatiles
    /// arrive continuously while any speech is audible, so logging them all
    /// would be thousands of events per drive on a quota'd, rate-limited logger
    /// — and would crowd out the low-frequency "voice cmd matched"/"voice cmd
    /// suppressed" events this pipeline is triaged with. The consumer applies
    /// the SAME rule to its per-transcript drop exits
    /// (`shouldLogDroppedTranscript`). A transcript carrying the one-shot
    /// first-hypothesis measurement is always logged — dropping it would lose
    /// the engine-comparison data point #120 exists for.
    func handleEngineTranscript(_ transcript: CommandTranscript, window: Int) {
        // A window already torn down is finishing what it heard (+Drain).
        guard window == listeningWindow else {
            noteDrainedTranscript(transcript)
            return
        }
        answerSession?.transcriberResults += 1 // #189: results out (+Telemetry)
        let firstHypothesisMs = consumeFirstHypothesisLatencyMs()
        if transcript.isFinal || !loggedVolatileThisSegment || firstHypothesisMs != nil {
            var attributes: [String: Any] = [
                "isFinal": transcript.isFinal,
                "len": transcript.text.count,
                "tokens": transcript.text.split(whereSeparator: \.isWhitespace).count,
            ]
            if let firstHypothesisMs { attributes["firstHypothesisMs"] = firstHypothesisMs }
            SentryLog.info("voice transcriber result", category: .voice, attributes: attributes)
        }
        loggedVolatileThisSegment = !transcript.isFinal
        commandChannel.yield(transcript)
    }

    /// Whether the engine we're about to `.start()` (after the analyzer-queue
    /// settle sleep above) is still the one `self.audioEngine` tracks. Pure
    /// identity check — no engine object is touched — so it's unit-testable
    /// without a live SpeechAnalyzer/AVAudioEngine pipeline (real engines "can't
    /// run headlessly", see SharedEngineTests). #100.4: production code passes
    /// `self.audioEngine` as `current`; this stays a free function of its inputs
    /// so tests can drive the exact race (nil / same / different engine) directly.
    nonisolated static func shouldStartEngine(_ engine: AVAudioEngine, tracking current: AVAudioEngine?) -> Bool {
        current === engine
    }

    /// Whether a fresh `startListening()` may begin: nothing is listening AND no
    /// earlier start is still working through its suspensions (#133 audit 1c).
    /// Both terms are load-bearing — `audioEngine == nil` alone lets a second
    /// caller in during the pre-engine awaits, `!startInFlight` alone lets one in
    /// once an engine is already running. Kept a free function of its inputs for
    /// the same reason as `shouldStartEngine` above: `startListening()` itself
    /// needs a live SpeechAnalyzer/AVAudioEngine, so the guard is only reachable
    /// in tests through the pure form production calls.
    nonisolated static func shouldBeginStart(startInFlight: Bool, audioEngine: AVAudioEngine?) -> Bool {
        !startInFlight && audioEngine == nil
    }

    func stopListening() {
        detectionTask?.cancel()
        detectionTask = nil

        // End of input: the mic comes down NOW, whatever the analyzer is
        // still doing — the app never listens under its own speech.
        inputContinuation?.finish()
        inputContinuation = nil
        stopLevelStream()
        removeEngineEventObservers()

        audioEngine?.inputNode.removeTap(onBus: 0)
        audioEngine?.stop()
        audioEngine = nil
        voiceProcessingStatus = nil

        // Finalize what was already heard instead of cancelling it (+Drain).
        drainAnalyzer()
        neuralVADActive = false
        speechEdgesSuspended = false // #208.7: a suspension never outlives its engine
        analyzerInputHeld.withLock { $0 = false } // #263.9: nor does a prompt hold
        resetSpeechDetection()

        Logger.voice.info("🔇 SilenceDetection: listening stopped")
    }

    // MARK: - Helpers

    private func cleanupAfterStartFailure() {
        detectionTask?.cancel()
        detectionTask = nil
        transcriptionTask?.cancel()
        transcriptionTask = nil
        analyzerTask?.cancel()
        analyzerTask = nil
        inputContinuation?.finish()
        inputContinuation = nil
        stopLevelStream()
        removeEngineEventObservers()
        audioEngine?.inputNode.removeTap(onBus: 0)
        audioEngine = nil
        voiceProcessingStatus = nil
        analyzer = nil
        neuralVADActive = false
        resetSpeechDetection()
    }

    private func stopLevelStream() {
        levelTask?.cancel()
        levelTask = nil
        levelContinuation?.finish()
        levelContinuation = nil
    }
}
