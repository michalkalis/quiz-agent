//
//  SilenceDetectionService+VAD.swift
//  Hangs
//
//  #185 track A (car test 2026-09-23): the speech state machine behind
//  auto-stop, fed by TWO detectors — the band-limited `EnergyVAD` on every tap
//  buffer, and Apple's SpeechDetector when it is paired
//  (`VADTuning.commandGateSensitivity`). Speech is active while EITHER says so.
//
//  What changed against the car test:
//  • The SpeechDetector alone never reported speech (16/16 recordings ended on
//    the 5 s window), so the energy detector is now the signal.
//  • Silence after speech was only re-checked when a detector event arrived;
//    a clock-driven check now fires at the hangover deadline regardless.
//  • Every answer recording starts from a clean slate (`beginAnswerDetection`)
//    and reports what the detectors saw (`endAnswerDetection`).
//

@preconcurrency import AVFoundation
import Clocks
import Foundation
import os

/// One answer recording's detection bookkeeping (`beginAnswerDetection`).
struct AnswerDetectionSession {
    let minSpeechDuration: TimeInterval
    let startedAt: AnyClock<Duration>.Instant
    /// #263.9: audio at the start kept but not judged (the go-tone).
    var ignoredLeadSecs: TimeInterval = 0
    var speechDetectorResults = 0
    var energyHeardSpeech = false
    /// #204: the neural detector's verdicts, and whether it stopped scoring
    /// and handed this recording back to the energy detector.
    var neuralHeardSpeech = false
    var neuralFellBack = false
    /// Audio time since the model last scored a buffer (fallback trigger).
    var neuralUnscoredSecs: TimeInterval = 0
    var speechDetectorHeardSpeech = false
    var levelBuffers = 0
    var speechSecs: TimeInterval = 0
    /// Audio time (sum of buffer durations, not wall clock) elapsed so far,
    /// and the deciding detector's first onset / latest release on that clock.
    var audioSecs: TimeInterval = 0
    var firstSpeechSecs: TimeInterval?
    var lastSpeechEndSecs: TimeInterval?
    /// #189 telemetry: non-empty results the on-device transcriber delivered
    /// during the recording (see `logDeafAnalyzerIfNeeded`).
    var transcriberResults = 0
}

extension SilenceDetectionService {
    // MARK: - Detector inputs

    /// One tap buffer's level (drained on the main actor from the tap).
    func handleInputLevel(_ sample: InputLevelSample) {
        lastLevelAt = clock.now
        lastLevelDb = sample.db
        // #208.7: during a read with the listener kept up the level is the
        // app's own voice — metered for the ring, never fed to the detector.
        if speechEdgesSuspended, answerSession == nil {
            inputLevelChannel.yield(InputLevel(db: sample.db, noiseFloorDb: energyVAD.noiseFloorDb))
            return
        }
        // #263.9: the go-tone at the start of the answer is kept, not judged.
        // A floor still calibrating takes it (the lower quartile ignores a
        // 140 ms tone); a measured one is left alone.
        if var session = answerSession, session.audioSecs + 1e-6 < session.ignoredLeadSecs,
           energyVAD.noiseFloorDb != nil {
            session.levelBuffers += 1
            session.audioSecs += sample.duration
            answerSession = session
            inputLevelChannel.yield(InputLevel(db: sample.db, noiseFloorDb: energyVAD.noiseFloorDb))
            return
        }
        let wasSpeaking = primarySpeaking || speechDetectorSpeaking
        let wasPrimarySpeaking = primarySpeaking
        energySpeaking = energyVAD.process(sample)
        let probability = currentProbability(sample)
        neuralSpeaking = neuralGate.process(probability: probability, duration: sample.duration)
        // #260: a steady-noise release dates the silence back to where the
        // level went flat — the answer ended there.
        let silenceLagSecs = wasPrimarySpeaking && !primarySpeaking && !usesNeuralDetector
            ? energyVAD.steadyReleaseSecs : 0
        inputLevelChannel.yield(InputLevel(db: sample.db, noiseFloorDb: energyVAD.noiseFloorDb))
        if primarySpeaking { utterancePeakDb = max(utterancePeakDb, sample.db) }
        if var session = answerSession {
            session.levelBuffers += 1
            // Timing for #197.6: onset is stamped when the buffer that
            // declared it ends; a release at the START of the buffer whose
            // level fell below the margin — not after the silence hangover.
            if primarySpeaking && !wasPrimarySpeaking && session.firstSpeechSecs == nil {
                session.firstSpeechSecs = session.audioSecs + sample.duration
            }
            if !primarySpeaking && wasPrimarySpeaking { session.lastSpeechEndSecs = session.audioSecs - silenceLagSecs }
            session.audioSecs += sample.duration
            if energySpeaking { session.energyHeardSpeech = true }
            if neuralSpeaking { session.neuralHeardSpeech = true }
            if primarySpeaking || speechDetectorSpeaking { session.speechSecs += sample.duration }
            fallBackIfNeuralSilent(&session, scored: probability != nil, duration: sample.duration)
            answerSession = session
        }
        applyCombinedSpeech(wasSpeaking: wasSpeaking, silenceLagSecs: silenceLagSecs)
    }

    /// One result from Apple's SpeechDetector (only when paired). Apple
    /// documents these as VAD-model errors only; counted per recording so a
    /// device test can see it, and a `speechDetected` result — should an iOS
    /// update ever deliver one — counts as speech.
    func handleSpeechDetectorResult(speechDetected: Bool) {
        let wasSpeaking = primarySpeaking || speechDetectorSpeaking
        speechDetectorSpeaking = speechDetected
        if var session = answerSession {
            session.speechDetectorResults += 1
            if speechDetected { session.speechDetectorHeardSpeech = true }
            answerSession = session
        }
        applyCombinedSpeech(wasSpeaking: wasSpeaking)
    }

    // MARK: - State machine

    /// Move the state machine on the combined opinion. Idempotent: called on
    /// every detector input, it only acts on a change (plus the per-event
    /// silence re-check the clock-driven check backs up).
    private func applyCombinedSpeech(wasSpeaking: Bool, silenceLagSecs: TimeInterval = 0) {
        let speaking = primarySpeaking || speechDetectorSpeaking
        guard speaking else {
            switch state {
            case let .speechActive(speechStart):
                let lag = Duration.milliseconds(Int((silenceLagSecs * 1000).rounded()))
                let since = max(speechStart, clock.now.advanced(by: .zero - lag))
                state = .silenceAccumulating(speechStart: speechStart, since: since)
                scheduleSilenceCheck(since: since)
                speechActivityChannel.yield(.paused(
                    speechSecs: speechStart.duration(to: since).timeInterval, peakDb: utterancePeakDb
                ))
                Logger.voice.debug("🔇 Silence detection: silence started after speech")
            case .silenceAccumulating:
                evaluateSilence()
            case .idle:
                break
            }
            return
        }

        // Barge-in: only when TTS is playing on an external audio route (echo
        // from the device speaker would trigger false positives). Fired on the
        // rising edge only — the energy detector reports every buffer.
        if isTTSPlaybackActive, isExternalAudioRoute() {
            if !wasSpeaking {
                bargeInChannel.yield(())
                Logger.voice.info("🗣️ Barge-in: speech detected during TTS on external route")
            }
            return
        }

        switch state {
        case .idle:
            state = .speechActive(since: clock.now)
            // Anchor the first-hypothesis latency clock (#120): measured from
            // VAD speech-start to the first transcriber result.
            pendingFirstHypothesisSince = clock.now
            silenceChannel.yield(.speechStarted)
            utterancePeakDb = lastLevelDb
            speechActivityChannel.yield(.began(levelDb: lastLevelDb, noiseFloorDb: energyVAD.noiseFloorDb))
            Logger.voice.debug("🔇 Silence detection: speech started")
            // Sentry only inside an answer recording: the energy detector also
            // runs through every command window, where this would be a flood.
            if let session = answerSession {
                SentryLog.info("vad speech began", category: .voice, attributes: [
                    "source": speechSourceTag,
                    "atMs": Self.milliseconds(session.startedAt.duration(to: clock.now)),
                ])
            }
        case let .silenceAccumulating(speechStart, _):
            // Resume the SAME utterance — keep its original start so a brief
            // mid-utterance pause doesn't reset the speech-duration clock.
            state = .speechActive(since: speechStart)
            cancelSilenceCheck()
            speechActivityChannel.yield(.resumed)
            Logger.voice.debug("🔇 Silence detection: speech resumed")
        case .speechActive:
            break
        }
    }

    /// Stop / keep waiting / drop a blip, once silence has accumulated. Reached
    /// from the clock-driven check at the hangover deadline and from any
    /// detector input in between.
    func evaluateSilence() {
        guard case let .silenceAccumulating(speechStart, since) = state else { return }
        let silenceElapsed = since.duration(to: clock.now).timeInterval
        let speechDuration = speechStart.duration(to: since).timeInterval
        let minSpeech = answerSession?.minSpeechDuration ?? VADTuning.minSpeechDurationSecs
        switch SilenceStopDecision.evaluate(
            speechDuration: speechDuration, silenceElapsed: silenceElapsed, minSpeechDuration: minSpeech
        ) {
        case .wait:
            break
        case .stop:
            cancelSilenceCheck()
            state = .idle
            silenceChannel.yield(.silenceAfterSpeech(duration: silenceElapsed))
            speechActivityChannel.yield(.ended)
            if answerSession != nil {
                SentryLog.info("vad speech ended", category: .voice, attributes: ["speechSecs": speechDuration])
            }
            Logger.voice.debug("🔇 Silence detection: threshold reached (\(String(format: "%.1f", silenceElapsed), privacy: .public)s)")
        case .rejectBlip:
            // Utterance too short (cough/blip/mic-pop) — drop it silently.
            cancelSilenceCheck()
            state = .idle
            speechActivityChannel.yield(.ended)
            Logger.voice.debug("🔇 Silence detection: rejected blip (\(String(format: "%.2f", speechDuration), privacy: .public)s speech)")
        }
    }

    /// Re-check the silence at `since + hangover` on the injected clock, so the
    /// stop never waits for a detector event that may not come.
    private func scheduleSilenceCheck(since: AnyClock<Duration>.Instant) {
        cancelSilenceCheck()
        let deadline = since.advanced(by: .milliseconds(Int((VADTuning.silenceHangoverSecs * 1000).rounded())))
        let clock = clock
        silenceCheckTask = Task { [weak self] in
            try? await clock.sleep(until: deadline, tolerance: nil)
            guard !Task.isCancelled else { return }
            self?.evaluateSilence()
        }
    }

    private func cancelSilenceCheck() {
        silenceCheckTask?.cancel()
        silenceCheckTask = nil
    }

    /// Back to a clean slate: no speech, no pending silence check, a fresh
    /// noise floor. Every listening window and every answer recording starts
    /// here (#185 H3 — a state left over from the command window must never
    /// decide an answer).
    func resetSpeechDetection() {
        cancelSilenceCheck()
        state = .idle
        energyVAD = EnergyVAD()
        energySpeaking = false
        neuralGate = NeuralVADGate()
        neuralSpeaking = false
        neuralEpoch = sileroVAD?.reset() ?? 0
        speechDetectorSpeaking = false
        lastLevelAt = nil
        pendingFirstHypothesisSince = nil
    }

    /// #208.7 — see the protocol. Resuming forgets whatever the read left
    /// in the speech state (an echo can hold it "speaking") but keeps the
    /// noise floor measured before the read: the cabin, not the app's voice.
    func suspendSpeechEdges(_ suspended: Bool) {
        guard speechEdgesSuspended != suspended else { return }
        speechEdgesSuspended = suspended
        cancelSilenceCheck()
        state = .idle
        energyVAD.clearSpeech()
        energySpeaking = false
        neuralSpeaking = false
        speechDetectorSpeaking = false
        pendingFirstHypothesisSince = nil
    }

    // MARK: - Answer detection session

    func beginAnswerDetection(minSpeechDuration: TimeInterval, carriesNoiseFloor: Bool, ignoredLeadSecs: TimeInterval) {
        let floor = carriesNoiseFloor ? energyVAD.noiseFloorDb : nil
        resetSpeechDetection()
        // #263.9: speech state is never carried (H3), the cabin's floor may be.
        if let floor { energyVAD = EnergyVAD(noiseFloorDb: floor) }
        answerSession = AnswerDetectionSession(
            minSpeechDuration: minSpeechDuration, startedAt: clock.now, ignoredLeadSecs: ignoredLeadSecs
        )
    }

    func endAnswerDetection() -> AnswerDetectionReport {
        defer { answerSession = nil }
        guard let session = answerSession else { return .empty }
        logDeafAnalyzerIfNeeded(session)
        // Still speaking when the recording ended (e.g. the cap): speech ran to the end.
        let lastSpeechEndSecs = primarySpeaking ? session.audioSecs : session.lastSpeechEndSecs
        let detector = answerSpeechDetector
        return AnswerDetectionReport(
            detector: detector,
            energyHeardSpeech: session.energyHeardSpeech,
            neuralHeardSpeech: neuralVADActive ? session.neuralHeardSpeech : nil,
            neuralPeakProbability: neuralGate.peakProbability,
            speechDetectorHeardSpeech: session.speechDetectorHeardSpeech,
            speechDetectorResults: speechDetectorPaired ? session.speechDetectorResults : nil,
            levelBuffers: session.levelBuffers,
            noiseFloorDb: energyVAD.noiseFloorDb,
            peakDb: energyVAD.peakDb,
            speechMs: Int((session.speechSecs * 1000).rounded()),
            ambiguousMs: Int((primaryAmbiguousSecs * 1000).rounded()),
            minSpeechMs: Int((session.minSpeechDuration * 1000).rounded()),
            firstSpeechMs: session.firstSpeechSecs.map { Int(($0 * 1000).rounded()) },
            lastSpeechEndMs: lastSpeechEndSecs.map { Int(($0 * 1000).rounded()) }
        )
    }

    var noSpeechWindowVerdict: NoSpeechWindowVerdict {
        guard let session = answerSession else { return .noAudio }
        let primaryHeardSpeech = usesNeuralDetector ? session.neuralHeardSpeech : session.energyHeardSpeech
        if primaryHeardSpeech || session.speechDetectorHeardSpeech { return .speechHeard }
        let staleAfter = Duration.milliseconds(Int((VADTuning.levelStaleAfterSecs * 1000).rounded()))
        guard let lastLevelAt, lastLevelAt.duration(to: clock.now) <= staleAfter else { return .noAudio }
        guard let floor = energyVAD.noiseFloorDb else { return .calibrating }
        guard floor > VADTuning.digitalSilenceDbfs else { return .noAudio }
        if usesNeuralDetector, neuralGate.peakProbability == nil { return .calibrating }
        guard primaryAmbiguousSecs < VADTuning.ambiguousActivityMaxSecs else { return .possibleSpeech }
        return .quiet
    }

    // MARK: - Helpers

    /// Consume the pending first-hypothesis latency anchor: milliseconds from
    /// VAD speech-start to now, or `nil` when no utterance is pending (already
    /// consumed, or the transcript preceded any VAD transition). One-shot per
    /// utterance — the metric means "how long until the engine said ANYTHING".
    func consumeFirstHypothesisLatencyMs() -> Int? {
        guard let since = pendingFirstHypothesisSince else { return nil }
        pendingFirstHypothesisSince = nil
        return Self.milliseconds(since.duration(to: clock.now))
    }

    private var speechSourceTag: String {
        switch (primarySpeaking, speechDetectorSpeaking) {
        case (true, true): "both"
        case (false, true): "speechDetector"
        default: usesNeuralDetector ? "neural" : "energy"
        }
    }

    private var primaryAmbiguousSecs: TimeInterval {
        usesNeuralDetector ? neuralGate.ambiguousSecs : energyVAD.ambiguousSecs
    }

    static func milliseconds(_ duration: Duration) -> Int {
        Int((duration.timeInterval * 1000).rounded())
    }

    private func isExternalAudioRoute() -> Bool {
        let outputs = AVAudioSession.sharedInstance().currentRoute.outputs
        let externalPorts: Set<AVAudioSession.Port> = [
            .bluetoothA2DP, .bluetoothHFP, .bluetoothLE,
            .carAudio, .airPlay, .headphones, .headsetMic,
        ]
        return outputs.contains { externalPorts.contains($0.portType) }
    }
}
