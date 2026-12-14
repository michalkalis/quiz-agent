//
//  RecordingCoordinator+PromptMic.swift
//  Hangs
//
//  #263.9 (founder, car test 2026-12-14): "After the app says 'answer' it must
//  record at once. We were already speaking and recording started a moment
//  later; the start of the word was lost." The mic engine came down for the
//  "Answer." line and only started again after it, behind the route guard:
//  analyzer, format settle, voice processing, a 50 ms beat, then the 0.3 s
//  noise calibration that swallowed a word said straight away.
//
//  Now, on a route without voice processing, the engine runs, held, under
//  the line that runs into the answer ("Answer.", the retry line), so after
//  the line only the route-tail guard (`AudioService.recordingSettle`) stands
//  between its end and kept audio:
//  • `kept` — the command window's engine was up without voice processing
//    (car A2DP, CarPlay, AirPlay, wired): it stays up.
//  • `startedUnderPrompt` — nothing was up on such a route: the engine starts
//    under the line.
//  • `cold` — every route where voice processing is or would be armed
//    (iPhone speaker/receiver, hands-free call, the diagnostics force switch),
//    and an engine still starting: exactly the old order — listener torn
//    down for the line, session restored, cold start after it. A
//    voice-processing engine holds the session in `.voiceChat`, and the line
//    under it would play at another loudness than the lines around it
//    (founder, drive 2026-12-14: the app's voice jumping in loudness).
//    Follow-up for this route after a device test of the loudness.
//  Held means the tap feeds the command transcriber nothing, no speech edge
//  is raised and no buffer is kept (`holdCaptureForPrompt`): the app never
//  transcribes or uploads its own voice (#119/#149).
//

import Clocks
import Foundation

/// What the prompt that runs into the answer did with the mic engine.
enum PromptMicWarmth: String, Sendable, Equatable {
    case kept
    case startedUnderPrompt
    case cold
}

extension RecordingCoordinator {
    /// Right before the line plays. `true`: the line must leave the engine
    /// up (`AudioDeviceState.playAppSpeech(_:keepsEngine:)`); `false`: tear
    /// it down for the line, as before.
    @discardableResult
    func holdMicForPrompt() -> Bool {
        promptEndedAt = nil
        let service = silenceDetectionService
        let warmth: PromptMicWarmth
        let liveArmsVoiceProcessing = service.voiceProcessingStatus.map {
            $0.armed || $0.mode.armsVoiceProcessing
        } ?? false
        let voiceProcessingRoute = liveArmsVoiceProcessing || service.nextStartArmsVoiceProcessing
        // A start still in flight is not kept: the window's own start
        // re-validates after it and would tear the engine down under the line.
        if voiceProcessingRoute || service.isStartingListening {
            warmth = .cold
        } else if service.isListening {
            closeCommandWindowKeepingEngine()
            warmth = .kept
        } else if mayOpenMicForAnswer {
            stopSilenceDetectionListening() // restores the session before the line, as before
            warmth = .startedUnderPrompt
        } else {
            warmth = .cold
        }
        attemptLedger.record(.route, "promptMic", warmth.rawValue)
        guard warmth != .cold else {
            promptMicHold = nil
            return false
        }
        service.holdCaptureForPrompt(true)
        promptMicHold = warmth
        if warmth == .startedUnderPrompt { startEngineUnderPrompt() }
        return true
    }

    /// The line ended (or was cut). Only for a question still waiting for
    /// its answer: a tap that already opened the mic has its own timing.
    func notePromptEnded() {
        guard quizState() == .askingQuestion else { return }
        promptEndedAt = clock.now
    }

    /// The recording the line led to did not happen (a pause, a skip, a
    /// refused start): give the engine back. A recording in progress owns
    /// the decision, so this never touches it.
    func releaseUnusedPromptHold() {
        guard quizState() != .recording else { return }
        promptEndedAt = nil
        guard promptMicHold != nil else { return }
        promptMicHold = nil
        silenceDetectionService.holdCaptureForPrompt(false)
        releaseAnswerEngineIfOwned()
    }

    /// The engine is up and the recording starts keeping its audio: the hold
    /// ends, the detection session starts, and only now the go-tone plays.
    ///
    /// #185 track A: a fresh detection session per recording — nothing the
    /// command window's VAD saw may decide this answer (H3) — with the lower
    /// blip bar when the whole answer can be one syllable ("c", "dva").
    /// #263.9: an engine that was already up keeps its noise floor (measured
    /// before the line, never on it), so an answer begun at once is heard;
    /// the go-tone's own lead is kept but not judged as speech.
    func beginKeepingAnswerAudio(sampleRate: Int, engineWasUp: Bool) {
        promptMicHold = nil
        let service = silenceDetectionService
        if service.isHeldForPrompt { service.holdCaptureForPrompt(false) }
        let capture = answerCapture
        capture.begin(sampleRate: sampleRate)
        service.setAnswerAudioSink { capture.append($0) }
        service.beginAnswerDetection(
            minSpeechDuration: currentQuestion()?.isMultipleChoice == true
                ? VADTuning.mcqMinSpeechDurationSecs
                : VADTuning.minSpeechDurationSecs,
            carriesNoiseFloor: engineWasUp,
            ignoredLeadSecs: VADTuning.goToneLeadSecs(outputLatency: VoiceProcessingPolicy.currentOutputLatency())
        )
        emitEarcon(.micLive) // 77.10: talk now — and from now on it is kept
        micWarm = engineWasUp
        promptToCaptureMs = promptEndedAt.map { SilenceDetectionService.milliseconds($0.duration(to: clock.now)) }
        promptEndedAt = nil
    }

    /// The same doors `startRecording` checks before it opens the mic: a
    /// start it would refuse is not made under the line either.
    private var mayOpenMicForAnswer: Bool {
        audioService.microphonePermissionStatus == .granted
            && !isSilentMode()
            && !isVoiceAllowanceSpent()
            && isAppForeground()
            && !audioService.isStreamingEngineActive
    }

    /// The recording owns the engine from here (`startedListenerForAnswer`);
    /// a hold released while it came up leaves nobody to stop it, so the
    /// start does it itself.
    private func startEngineUnderPrompt() {
        startedListenerForAnswer = true
        let service = silenceDetectionService
        Task { [weak self] in
            await service.startListening()
            guard let self, service.isListening, promptMicHold == nil,
                  quizState() != .recording, !startedListenerForAnswer
            else { return }
            stopSilenceDetectionListening()
        }
    }
}
