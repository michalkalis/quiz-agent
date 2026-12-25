//
//  RecordingCoordinator+Capture.swift
//  Hangs
//
//  Capture lifecycle (#113 T5): toggle/start recording, silence detection,
//  and audio-interruption recovery. What an empty recording leads to lives in
//  +EmptyAnswer (#185). #208.8: the answer is always recorded on the device and
//  transcribed by the backend (OpenAI); the ElevenLabs realtime path is gone.
//

import Clocks
import Foundation
import os
import Sentry

// MARK: - Recording Lifecycle

extension RecordingCoordinator {
    /// Toggle recording: start if asking a question, stop and submit if recording
    func toggleRecording() async {
        switch quizState() {
        case .askingQuestion:
            cancelThinkingTime()
            await startRecording(trigger: .tap)
        case .recording:
            cancelAutoStopRecordingTimer()
            await stopRecordingAndSubmit()
        default:
            break
        }
    }

    /// Start recording the user's voice answer
    /// Handles audio preparation, state transitions, and error rollback
    /// `trigger` decides what happens to a question read-out in progress (+Trigger).
    func startRecording(trigger: RecordingTrigger = .tap) async {
        // #263.9: a start that never reaches the sink gives back the engine
        // the line before it held.
        defer { releaseUnusedPromptHold() }
        // Silent mode (founder 2026-11-22): nothing in the quiz listens. The
        // think window never arms there; this covers every other way in.
        guard !isSilentMode() else {
            Logger.audio.info("🎙️ startRecording refused — silent mode")
            return
        }
        // #240: iOS hands an app without mic access silence. Recording it
        // uploaded an empty answer and the player heard "didn't catch that",
        // twice per question. The listen bar says the mic is off instead
        // (`.micOff`), and the question stays answerable by tapping or typing.
        guard audioService.microphonePermissionStatus != .denied else {
            if quizState() == .askingQuestion {
                trackAnalytics(.voiceCaptureFailed(reason: .micDenied, questionId: currentQuestion()?.id))
            }
            Logger.audio.info("🎙️ startRecording refused — microphone access is denied")
            return
        }

        // Free tier split (2026-11-21): no voice answers left this month. The
        // mic stays closed, as with the mic denied above, and the question
        // stays answerable by typing or tapping; the notice comes once.
        guard !isVoiceAllowanceSpent() else {
            Logger.audio.info("🎙️ startRecording refused — voice answers are used up this month")
            if quizState() == .askingQuestion { voiceAllowanceSpent(nil) }
            return
        }

        // #185 (founder 2026-09-24): a manual start stops the read-out, the
        // hands-free one waits for it to end — see RecordingCoordinator+Trigger.
        let readOut = await resolveQuestionReadOut(for: trigger)
        guard readOut != .abandon else { return }

        // Backgrounded → never open the mic. Auto-record's thinking-time
        // countdown can fire after question TTS finishes in the background
        // (UIBackgroundModes audio keeps us running); stay on the question
        // instead — the user taps the mic or says "start" once foregrounded.
        guard isAppForeground() else {
            // #171 Track H: remember WHEN the window was due to open. The
            // countdowns keep running in the background (founder decision), so
            // foregrounding must either open the mic (window still has time) or
            // close the question out on the no-answer sheet — never leave the
            // driver parked on a question whose countdown ran out unseen.
            if backgroundSuppressedRecordingAt == nil {
                backgroundSuppressedRecordingAt = clock.now
            }
            Logger.audio.info("🎙️ startRecording suppressed — app is backgrounded")
            return
        }

        // Mutual single-engine guard (#109): the feedback sheet can hold the shared
        // AVAudioEngine while dictating, and the auto-record / thinking-time timers
        // keep ticking under the modal sheet — so this is reachable. Never open a
        // second engine on top of it (the #64/#77 two-engine crash class); stay on
        // the question, the user records once the sheet closes.
        guard !audioService.isStreamingEngineActive else {
            Logger.audio.info("🎙️ startRecording suppressed — shared audio engine already active (feedback dictation)")
            return
        }

        backgroundSuppressedRecordingAt = nil
        setErrorMessage(nil)
        // #186 step 1: a rejected edge (the quiz already left the question)
        // must not go on to open the mic — it used to, and only the engine-up
        // guard below caught it.
        guard transition(to: .recording) else { return }
        // Every recording is a new attempt: whatever the previous one still has
        // in flight (an upload, a transcript, a prompt) can no longer land here.
        let attempt = attemptLedger.begin("recording.\(trigger.rawValue)")
        recordingTrigger = trigger
        micOpenDelayMs = nil
        recordingEchoLine = takeLastSpokenLine() // #243.4
        // After the transition, as #178 orders the MCQ tap: the interrupted
        // read's tail then sees `.recording` and arms no countdown.
        if readOut == .interrupt {
            attemptLedger.record(.tap, "recording.interruptsReadOut", trigger.rawValue)
            await stopQuestionReadOut()
        }
        // A tap during the "didn't catch that" prompt: the mic must not open on
        // top of the app still talking.
        if isSpeakingRetryPrompt {
            cancelRetryPrompt()
            await audioService.stopPlayback()
        }
        // Either stop above may have suspended; a teardown in that gap wins.
        guard quizState() == .recording, attemptLedger.owns(attempt, "recording.start") else { return }
        // Nothing has been heard in THIS recording yet — the flag is what
        // `armRecordingWindow` reads to catch a speech signal that arrived while
        // the engine was still coming up, so it must not carry over from the
        // previous one.
        speechDetectedDuringAutoRecord = false
        // 77.10's mic-live tone plays when audio starts being kept (#263.9:
        // it used to play here, before the engine came up, and the player
        // spoke into nothing) — `beginKeepingAnswerAudio`.

        // #131 Track B armed the recording window HERE, before the engine was up,
        // so the button never showed a blank countdown during the handshake.
        // #173 moves it to each path's "the mic is now actually open" line
        // (`armRecordingWindow`): the window it arms is 5 s of "time to start
        // speaking", and starting that clock while the WebSocket is still
        // connecting spends the driver's time on our setup — on a slow start it
        // ran out before the mic ever opened and submitted an empty answer. The
        // button is numberless for the setup gap, which is honest: there is
        // nothing to count down yet.
        //
        // The HIDDEN cap is armed here all the same. It is not a countdown, it
        // is the promise that this recording ends: an engine that never comes
        // up would otherwise leave the mic open in `.recording` with no
        // deadline at all, which is the guarantee #131 Track B's arming used
        // to carry.
        armRecordingDeadAirCap(deadAirCap)

        // Local VAD → WAV → backend transcription (#184; the only path since #208.8).
        await startBatchRecording(attempt: attempt)
    }

    /// Arm the recording window at the one moment it is honest: the mic is open.
    ///
    /// `hasSpeechSignal` is what decides its length (#173). The short "time to
    /// start speaking" can only be retired by the on-device VAD; a path without
    /// it keeps the dead-air cap as its
    /// visible window, or the mic would close mid-sentence with nothing able to
    /// say the driver was speaking.
    private func armRecordingWindow(hasSpeechSignal: Bool) {
        startAutoStopRecordingTimer(hasSpeechSignal ? speechStartWindow : deadAirCap, deadAirCap)
        micOpenDelayMs = attemptLedger.latency.elapsedMs(questionId: currentQuestion()?.id)

        // The driver may already have been heard while the engine was coming up
        // (auto-record's VAD fires `.speechStarted` exactly ONCE per recording).
        // Retiring the countdown is guarded on there being one, so a signal that
        // landed in the setup gap would be swallowed and the 5 s would then run
        // out under an answer already in progress.
        if speechDetectedDuringAutoRecord { onSpeechStarted() }
    }

    /// Start the batch answer recording (#184 track B).
    ///
    /// The shared mic engine (SilenceDetectionService) is the recorder: its tap
    /// tees the post-voice-processing PCM the on-device VAD already sees into
    /// `answerCapture`, the VAD's silence-after-speech ends the recording for
    /// EVERY recording (auto and manual), and the WAV goes to the backend for
    /// transcription (OpenAI since #208). No `AVAudioRecorder` next to the engine any more: that was
    /// a second mic client that never saw the voice processing (#64/#77 class).
    private func startBatchRecording(attempt: AttemptID) async {
        await audioService.prepareForRecording()
        // #263.9: an engine already running (held under the line, or the
        // command window's) records at once; its floor needs no calibration.
        let engineWasUp = silenceDetectionService.isListening && !silenceDetectionService.isStartingListening
        if promptMicHold == .kept { startedListenerForAnswer = true } // as when the recording started it

        // The engine is normally already up — the command window armed it after
        // the question TTS. Voice commands OFF (or a window that never armed)
        // means nobody did, so this recording starts it and later stops it.
        // #189 H2: a start still in flight (the sheet's listener settling after
        // the read-back, typically on Bluetooth) is adopted — but only once it
        // has landed: the capture's sample rate is the one that start picks
        // (8 kHz on a narrowband route), and until then there is no audio.
        var listener = promptMicHold.map { "prompt.\($0.rawValue)" } ?? "window"
        if !silenceDetectionService.isListening, !silenceDetectionService.isStartingListening {
            startedListenerForAnswer = true
            listener = "own"
            await silenceDetectionService.startListening()
        } else if silenceDetectionService.isStartingListening {
            listener = "adoptedStart"
            await awaitListenerStartInFlight()
        }

        // #174: the dead-air cap armed in `startRecording` (or a teardown) may
        // have ended this recording while the engine was still coming up — the
        // state is no longer `.recording`. Arm nothing; release what we own.
        // #186: `.recording` of a NEWER attempt (the #185 auto-retry re-entered
        // it during this handshake) is not ours either.
        guard quizState() == .recording, attemptLedger.owns(attempt, "batchRecording.engineUp") else {
            releaseAnswerEngineIfOwned()
            Logger.audio.info("🎙️ Recording ended during engine start — no capture armed")
            return
        }

        // No engine and none coming up (the recognizer setup failed — the
        // #77 degrade-to-buttons case): the mic button must still work, so fall
        // back to the plain recorder rather than refusing to record.
        guard silenceDetectionService.isListening || silenceDetectionService.isStartingListening else {
            startedListenerForAnswer = false
            promptMicHold = nil
            if silenceDetectionService.isHeldForPrompt { silenceDetectionService.holdCaptureForPrompt(false) }
            await startLegacyRecorderFallback()
            return
        }

        let sampleRate = Int(silenceDetectionService.answerAudioSampleRate)
        speechDetectedDuringAutoRecord = false
        noSpeechWindowDeferral = nil
        beginKeepingAnswerAudio(sampleRate: sampleRate, engineWasUp: engineWasUp)
        startSilenceDetection(service: silenceDetectionService, attempt: attempt)

        // The capture is armed and the VAD's `.speechStarted` is the speech
        // signal, so this path gets the founder's 5 s "time to start speaking".
        armRecordingWindow(hasSpeechSignal: true)

        // #185 track C: the ACTUAL voice processing of the engine that records
        // (the route decides it, not the switch alone); "pending" while the
        // engine is still coming up.
        let voiceProcessing = silenceDetectionService.voiceProcessingStatus
        SentryLog.info("answer recording started", category: .audio, attributes: [
            "path": "batch",
            "listener": listener,
            "inputPort": VoiceProcessingPolicy.currentInputPort(),
            "outputPort": VoiceProcessingPolicy.currentOutputPort(),
            "inputHz": sampleRate,
            "voiceProcessing": voiceProcessing?.armed ?? false,
            "vpMode": voiceProcessing?.mode.rawValue ?? "pending",
        ])
    }

    /// The pre-#184 recorder (`AVAudioRecorder`, M4A): no voice processing and
    /// no VAD, so the hidden dead-air cap is what ends it. Fail-loud in the
    /// telemetry — a device that lands here every time has a broken mic engine.
    private func startLegacyRecorderFallback() async {
        do {
            try audioService.startRecording()
            usesLegacyRecorder = true
            emitEarcon(.micLive) // #263.9: the recorder runs — talk now
            micWarm = false
            promptToCaptureMs = promptEndedAt.map { SilenceDetectionService.milliseconds($0.duration(to: clock.now)) }
            promptEndedAt = nil
            SentryLog.warn("answer recording on legacy recorder", category: .audio, attributes: [
                "reason": "mic_engine_unavailable",
                "inputPort": VoiceProcessingPolicy.currentInputPort(),
            ])
            // No speech signal on this path (no VAD, no partial transcripts):
            // the dead-air cap is the visible window, as before #173.
            armRecordingWindow(hasSpeechSignal: false)
        } catch {
            cancelAutoStopRecordingTimer() // mic never opened — drop the window
            trackCaptureFailure(.recorderFailed)
            setIsAutoRecording(false)
            speechDetectedDuringAutoRecord = false
            transition(to: .askingQuestion)
            setErrorMessage(String(localized: "Recording failed: \(error.localizedDescription)", bundle: .interface, locale: .interface, comment: "Inline error when audio recording fails; placeholder is the underlying error"))

            Logger.audio.error("❌ Recording failed to start: \(error, privacy: .public)")
        }
    }

    /// #189 H2: wait — bounded, on the injected clock — for a listener start
    /// someone else began (the same budget the confirmation countdown waits
    /// for it, `VoiceCommandCoordinator.listenerSettleBudgetMs`). A cancelled
    /// recording stops waiting; the owner check after it decides what's next.
    private func awaitListenerStartInFlight() async {
        var waitedMs = 0
        while silenceDetectionService.isStartingListening,
              waitedMs < VoiceCommandCoordinator.listenerSettleBudgetMs {
            do {
                try await clock.sleep(for: .milliseconds(100))
            } catch {
                return
            }
            waitedMs += 100
        }
    }

    /// Stop the shared mic engine again — only when THIS recording started it.
    func releaseAnswerEngineIfOwned() {
        guard startedListenerForAnswer else { return }
        startedListenerForAnswer = false
        stopSilenceDetectionListening()
    }

    /// Drop an in-progress batch capture without submitting — the teardown
    /// paths (interruption, background, a typed answer superseding the mic).
    func abandonAnswerCapture() {
        if promptMicHold != nil {
            promptMicHold = nil
            silenceDetectionService.holdCaptureForPrompt(false)
        }
        promptEndedAt = nil
        silenceDetectionService.setAnswerAudioSink(nil)
        _ = silenceDetectionService.endAnswerDetection()
        answerCapture.cancel()
        savedRecordingStamp = nil
        releaseAnswerEngineIfOwned()
        if usesLegacyRecorder {
            usesLegacyRecorder = false
            Task { [audioService] in _ = try? await audioService.stopRecording() }
        }
    }

    // MARK: - Silence Detection

    /// Subscribe to silence events and auto-stop recording when silence threshold reached
    private func startSilenceDetection(service: SilenceDetectionServiceProtocol, attempt: AttemptID) {
        cancelSilenceDetection()

        // Acquired synchronously (see startCommandConsumer): an event fired right
        // after this call must buffer into the new stream, not race task startup.
        let silenceStream = service.makeSilenceEventStream()
        let task = Task { [weak self] in
            for await event in silenceStream {
                guard let self, !Task.isCancelled else { break }
                guard self.quizState() == .recording else { continue }
                // #186: a VAD event of a recording that is no longer the
                // current attempt must not stop (and submit) the new one.
                guard self.attemptLedger.owns(attempt, "vad.event") else { break }

                switch event {
                case .speechStarted:
                    self.attemptLedger.record(.speech, "vad.speechStarted")
                    self.noteSpeechStarted()
                case let .silenceAfterSpeech(duration):
                    self.attemptLedger.record(.speech, "vad.silenceAfterSpeech")
                    Logger.audio.debug("🔇 Auto-record: silence threshold reached (\(String(format: "%.1f", duration), privacy: .public)s), auto-stopping")
                    await self.stopRecordingAndSubmit(reason: .vad)
                    return
                }
            }
        }
        taskBag.add(task, key: .silenceDetection)
        startInputLevelFeed(service: service, attempt: attempt)
    }

    /// #185 track F: pipe the engine's per-buffer level into `inputLevel` for
    /// the listen bar's glow — for this recording only. Acquired synchronously
    /// like the silence stream; the owner check is the cheap equality path of
    /// `owns`, so running it per buffer costs nothing until the attempt is
    /// superseded, at which point the feed ends.
    private func startInputLevelFeed(service: SilenceDetectionServiceProtocol, attempt: AttemptID) {
        let levels = service.makeInputLevelStream()
        let meter = inputLevel
        let task = Task { [weak self] in
            for await level in levels {
                guard let self, !Task.isCancelled else { break }
                guard self.quizState() == .recording else { continue }
                guard self.attemptLedger.owns(attempt, "inputLevel") else { break }
                meter.ingest(Double(level.normalized))
            }
        }
        taskBag.add(task, key: .inputLevel)
    }

    /// The driver is audibly answering — recorded once per recording by the
    /// on-device VAD.
    ///
    /// #173: this is also what retires the visible "time to start speaking"
    /// countdown. The two are the same fact, so they share one funnel — setting
    /// the flag without hiding the countdown would leave the driver watching a
    /// 5 s clock run out under an answer already in progress.
    func noteSpeechStarted() {
        // #185 track F (founder 2026-09-24): a gentle tone the moment the
        // driver is first heard — once per recording; the flag is the gate.
        if !speechDetectedDuringAutoRecord { emitEarcon(.speechStart) }
        speechDetectedDuringAutoRecord = true
        onSpeechStarted()
    }

    /// #185 track A (founder 2026-09-24): the visible 5 s "time to start
    /// speaking" window may end a batch recording only when the on-device
    /// detector demonstrably works and heard nothing that could be speech. In
    /// the car the old detector heard nothing ever, so every answer was cut at
    /// 5 s. When the detector cannot vouch, the countdown just disappears and
    /// the hidden dead-air cap ends the recording instead — a late or quiet
    /// answer is never cut off by a deaf detector. The legacy recorder (its
    /// window IS the cap) keeps the plain expiry.
    func noSpeechWindowMayEndRecording() -> Bool {
        guard !usesLegacyRecorder else { return true }
        let verdict = silenceDetectionService.noSpeechWindowVerdict
        guard !verdict.mayEndRecording else { return true }
        noSpeechWindowDeferral = verdict
        onSpeechStarted() // hides the countdown; the dead-air cap keeps running
        Logger.audio.info("🎙️ No-speech window deferred to the cap (\(verdict.rawValue, privacy: .public))")
        return false
    }

    // MARK: - Audio Interruption

    /// Recover from an audio-session interruption (e.g. an incoming phone call)
    /// that tore down the recording. Leaves `.recording`, drops the capture,
    /// and clears the recording timers so no recording is stranded after the
    /// call (#67 Part A). No-op unless we were recording.
    func handleAudioInterruption() {
        guard quizState() == .recording else { return }
        // #186: the interrupted recording's in-flight results lose ownership.
        attemptLedger.begin("interruption")
        cancelAutoStopRecordingTimer()
        cancelSilenceDetection()
        abandonAnswerCapture()
        setIsAutoRecording(false)
        speechDetectedDuringAutoRecord = false
        transition(to: .askingQuestion)
        setErrorMessage(String(localized: "Recording interrupted. Tap the mic to try again.", bundle: .interface, locale: .interface, comment: "Shown when a phone call or other audio interruption stops recording"))
        Logger.audio.warning("⚠️ Recording interrupted by audio session — reset to ready state")
    }
}
