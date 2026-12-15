//
//  AudioDeviceState+Readout.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8: the engine side of the
//  read-out diagnostic (`ReadoutRecorder`). Every read path takes the
//  listener down before the app speaks (#119/#149). With the diagnostic on,
//  on a route without voice processing, it instead holds the engine the way
//  #263.9 holds it under "Answer." (`holdCaptureForPrompt`: the command
//  transcriber gets nothing, no speech edge is raised), or starts it held
//  under the clip when none was up, and tees the raw mic into the recorder.
//  When the clip ends the engine is stopped, so the read's tail finds
//  exactly the state it always found (listener down) and runs unchanged.
//  No session category, mode or option is touched, no second engine is
//  started, and TTS never waits for the mic: the start runs beside the clip.
//
//  Off (the default, and always in the App Store build) nothing here runs:
//  `takeListenerDownForSpeech` is the plain `stopSilenceDetectionListening()`.
//

import Foundation

extension AudioDeviceState {
    /// Before app speech. Without a read-out recording: the listener comes
    /// down, as always. With one: the engine stays up, held, and records.
    func takeListenerDownForSpeech(recording clip: ReadoutClip?) {
        guard let clip, beginReadout(clip) else {
            stopSilenceDetectionListening()
            return
        }
    }

    /// The bytes about to be played, for the clip's sidecar.
    func noteReadoutPlayback(_ audio: @autoclosure () -> Data?) {
        guard let recorder = readoutRecorder, recorder.isRecording, let audio = audio() else { return }
        recorder.notePlayback(audio)
    }

    /// The clip ended (or was cut). File it, then give the engine back:
    /// stopped, as a read leaves it — unless an answer recording took it over
    /// meanwhile (a tap during the read); its own paths release it.
    func endReadout() {
        guard let recorder = readoutRecorder, recorder.isRecording else { return }
        let service = silenceDetectionService
        recorder.finish(on: service)
        guard !isAnswerInProgress() else { return }
        service.holdCaptureForPrompt(false)
        stopSilenceDetectionListening()
    }

    /// The same route rule and doors as `RecordingCoordinator.holdMicForPrompt`:
    /// never on a voice-processing route (the session would switch to
    /// `.voiceChat` and the clip change loudness), never over a start in
    /// flight, a held prompt or an answer.
    private func beginReadout(_ clip: ReadoutClip) -> Bool {
        guard let recorder = readoutRecorder, recorder.isEnabled(), !recorder.isRecording else { return false }
        let service = silenceDetectionService
        guard !service.voiceProcessingRouteNow,
              !service.isStartingListening,
              !service.isHeldForPrompt,
              !isAnswerInProgress(),
              audioService.microphonePermissionStatus == .granted,
              !audioService.isStreamingEngineActive
        else { return false }
        let startsEngine = !service.isListening
        if startsEngine {
            stopSilenceDetectionListening() // the barge-in and consumer teardown every read does
        } else {
            closeCommandWindowKeepingEngine()
        }
        service.holdCaptureForPrompt(true)
        recorder.begin(clip, on: service)
        attemptLedger.record(.route, "readout.begin", startsEngine ? "startedUnderClip" : "kept")
        if startsEngine { startEngineUnderClip() }
        return true
    }

    /// Beside the clip, never before it. A start that lands after the clip
    /// ended is not wanted by the read (it stopped what was there), so it is
    /// stopped again unless capture is legal by now (the read's tail re-armed
    /// the listener and adopted this start) or an answer took it.
    private func startEngineUnderClip() {
        let service = silenceDetectionService
        Task { [weak self] in
            await service.startListening()
            guard let self, service.isListening, readoutRecorder?.isRecording != true,
                  !mayCaptureAudio(), !answerRecordingOwnsListener()
            else { return }
            stopSilenceDetectionListening()
        }
    }
}
