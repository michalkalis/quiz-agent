//
//  VoiceCommandCoordinator+Listening.swift
//  Hangs
//
//  The windowed native-English command listener (#77, task 77.5): the WINDOW
//  (which screen, if any, is currently listening — armed on Home /
//  Question-after-TTS / Confirmation / Result; torn down during TTS and NEVER
//  during recording) and the CONSUMER loop that pumps each transcript —
//  volatile hypothesis or final — into `handleCommandTranscript`. What a
//  transcript then MEANS lives in +Routing.swift, split out past the ~300-line
//  cap along that same seam; the policy that makes volatile results safe lives
//  in +Utterance.swift. Defensive degrade (E-fallback): no recognizer / a failed
//  setup simply means no transcripts flow — the manual mic-button flow is
//  untouched.
//

import Foundation

/// #189: the confirmation/no-answer sheet's own listening-indicator state — see
/// `VoiceCommandCoordinator.sheetListenerState`.
enum SheetListenerState: Equatable {
    case readingBack
    case listening
}

extension VoiceCommandCoordinator {
    // MARK: - Window

    /// CAPTURE policy (#149): may the audio engine / input tap be live at all
    /// right now? This — not the command screen below — is what every arming
    /// path must consult. It governs the ENGINE and barge-in; the window below
    /// governs only whether the command consumer is armed and how the matcher
    /// is scoped. Keeping them as two named predicates is the point: a future
    /// change to *which screens accept which commands* must never be able to
    /// take the microphone (or barge-in) with it, and vice versa.
    var mayCaptureAudio: Bool {
        // Master switch (#96 P2): the founder-facing Settings toggle. It is a
        // CAPTURE switch, not a routing filter (#149 F3) — with it off the mic
        // must stay down for the rest of the session, not merely stop matching
        // commands. Before this, flipping it off tore the listener down once
        // and the next question's TTS tail put the mic straight back up.
        if !settings().voiceCommandsEnabled { return false }

        // Backgrounded → never armed: the mic input must never be (re-)armed
        // while the app is in the background, even by a refreshCommandWindow()
        // racing the scene-phase teardown (mic-in-background fix).
        if !isAppForeground() { return false }

        // Down during ANY TTS (the recognizer must never transcribe the app's
        // own playback — #119 widened this from question-only to feedback too)
        // and during any recording (the answer window is the Slovak ElevenLabs
        // stream — time-disjoint from command listening). #208.7: the one
        // exception is the question read an echo-cancelling listener was kept
        // up through (+Reading) — and only that engine: with it gone, nothing
        // may start one under the playing clip.
        if isRecordingActive { return false }
        if isPlayingTTS(), !listensThroughQuestionRead { return false }

        // #171 Track D / #173: a paused quiz is frozen — every countdown is
        // cancelled and the mic must come down with them, or "paused" would
        // still be listening for "znova". Gating HERE (not in
        // `currentCommandScreen`) is what makes a foreground return honour the
        // pause: `.active` re-runs `refreshCommandWindow()`, which finds capture
        // disallowed and tears the listener down again instead of re-arming.
        if isQuizPaused() { return false }

        return isCaptureSafeQuizState
    }

    /// Quiz states whose audio session is live enough to run the engine.
    /// `.finished` is the one that bites (#149 F4): `endQuizWithResults()`
    /// deactivates the session, and a question-TTS tail resuming afterwards
    /// used to start the engine on top of it. Structural, so the fix does not
    /// depend on each tail remembering its own `Task.isCancelled` guard.
    private var isCaptureSafeQuizState: Bool {
        switch quizState() {
        case .idle, .askingQuestion, .processing, .showingResult: true
        // #188 G1/G3: only once the screen's spoken line has played (and, at
        // the set end, the released session is back up as the quiet one), so
        // a tail resuming after the quiz ended still finds capture closed.
        case .error, .finished: quizEndCommandsArmed()
        default: false // startingQuiz / skipping / recording
        }
    }

    /// The command screen active for the current quiz state, or `nil` when the
    /// command consumer must be torn down. Capture policy plus the screen map:
    /// this is the single source of truth for SCOPING the matcher, and for
    /// whether the consumer is armed at all.
    var currentCommandScreen: VoiceCommandScreen? {
        guard mayCaptureAudio else { return nil }

        switch quizState() {
        // #257.5: Home (or a pack's Start quiz, #117), between quizzes, only
        // while the façade says it is armed.
        case .idle: return isHomeStartArmed() ? .home : nil
        case .askingQuestion: return .question
        case .processing: return isNoAnswerSheet() ? .noAnswer : .confirmation
        case .showingResult: return resultNextCommandArmed() ? .result : nil
        case .error: return .error
        case .finished: return .setEnd
        default: return nil // startingQuiz / skipping / recording
        }
    }

    /// Whether an answer recording (batch or streaming) is live. The command
    /// listener is NEVER armed while this is true.
    var isRecordingActive: Bool { quizState() == .recording }

    /// Hint for the on-screen "LISTENING FOR COMMANDS" indicator (77.12), or
    /// `nil` when the cue must be hidden. A view shows a `ListenBar` iff this
    /// is non-nil. Gated on the recognizer being `.ready`: if the on-device
    /// assets failed to install, the cue must NOT claim to be listening.
    var commandListenerHint: String? {
        guard commandCapturePhase == .listening,
              let screen = currentCommandScreen,
              commandAvailability == .ready else { return nil }
        return VoiceCommandLexicon.hint(on: screen, language: commandLanguage)
    }

    /// #189 (founder feedback 2026-09-29): which state the confirmation/
    /// no-answer sheet's OWN listening indicator is in, or `nil` when nothing
    /// is coming at all (voice commands off, recognizer unavailable, paused,
    /// backgrounded, or this isn't the sheet's quiz state). Unlike
    /// `commandListenerHint` — which only ever reports LIVE, so the sheet had
    /// no indicator during the read-back + engine-restart gap right after it
    /// opened (~4 s: TTS, playback, engine settle) — this covers the sheet's
    /// whole lifetime: `.readingBack` before the listener reports LIVE,
    /// `.listening` once it has.
    var sheetListenerState: SheetListenerState? {
        guard settings().voiceCommandsEnabled, isAppForeground(), !isQuizPaused(),
              commandAvailability == .ready, quizState() == .processing else { return nil }
        return commandCapturePhase == .listening ? .listening : .readingBack
    }

    /// Arm or tear down the command/VAD listener to match the current window.
    /// Idempotent (the underlying choke points are).
    func syncCommandListenerWindow() async {
        // #189 H1: since #184 the shared engine IS the answer recorder, so a
        // window sync during a recording must leave it alone — a return from
        // Control Center, minimizing or the Settings toggle used to tear it
        // down and the answer went deaf. The recording's own stop /
        // interruption / background paths release the engine. A pause is the
        // exception: it ends the recording (stop → submit), and the mic comes
        // down with it (#173).
        if isRecordingActive, !isQuizPaused() { return }
        restartListenerIfCommandsBecameReady() // #237
        if let screen = currentCommandScreen {
            // #136 (founder decision B): set-end listening runs under the QUIET
            // mixable session — external audio keeps playing while the app
            // waits for "next". In-quiz windows keep whatever session
            // startNewQuiz configured (ducking included).
            if screen == .setEnd || screen == .home {
                await configureQuietListeningSession()
                // CARQUIZ-X: the switch suspends; if the window moved on
                // meanwhile, arm the window that is current now.
                guard currentCommandScreen == screen else { return await syncCommandListenerWindow() }
                // #208.5: a quiz engine still up here would keep `.voiceChat`
                // (call volume) there; the restart below comes up without it.
                if silenceDetectionService.voiceProcessingStatus?.armed == true {
                    stopSilenceDetectionListening()
                }
            }
            // The recognizer is biased toward this screen's commands only.
            silenceDetectionService.setCommandScreen(screen)
            await startSilenceDetectionListening()
        } else {
            stopSilenceDetectionListening()
        }
    }

    /// Fire-and-forget window refresh for synchronous call sites (state
    /// transitions). Kept off the hot transition path so a state change is
    /// never blocked on audio-engine setup.
    func refreshCommandWindow() {
        Task { [weak self] in await self?.syncCommandListenerWindow() }
    }

    /// #185 5.2 (founder 2026-09-24): bring the window up and report whether
    /// the command listener is actually LIVE — engine running, consumer
    /// listening. The confirmation countdown starts only then: in the car the
    /// mic took up to 3 s to settle after the read-back ("command mic settled
    /// late"), and the 5 s countdown was spent on a deaf mic. `false` (voice
    /// commands off, recognizer unavailable, a failed start) means no listener
    /// is coming, and the countdown must not wait for one.
    func armCommandWindowReportingLive() async -> Bool {
        await syncCommandListenerWindow()
        // A start already in flight (another window sync, a route-change
        // restart) owns the engine: ours returned at once, so wait for that
        // one to settle — bounded, on the injected clock.
        var waitedMs = 0
        while silenceDetectionService.isStartingListening, waitedMs < Self.listenerSettleBudgetMs {
            try? await clock.sleep(for: .milliseconds(100))
            waitedMs += 100
        }
        return currentCommandScreen != nil
            && commandCapturePhase == .listening
            && silenceDetectionService.isListening
    }

    /// The real start settles the mic for up to 12 × 250 ms; a little over.
    static let listenerSettleBudgetMs = 4000

    // MARK: - Consumer

    /// Start consuming English transcripts (volatile hypotheses AND finals) and
    /// routing them through the screen-scoped matcher. Called when the listener
    /// arms; idempotent
    /// (re-adding under the same TaskKey cancels the previous consumer). Drives
    /// the capture phase to `.armed → .listening`.
    func startCommandConsumer() {
        let service = silenceDetectionService
        if let screen = currentCommandScreen {
            service.setCommandScreen(screen)
            openCommandWindowReport(on: screen)
        }
        applyCaptureEvent(.arm)
        applyCaptureEvent(.listen)

        // Fresh stream per arm (StreamChannel): a cancelled predecessor can no
        // longer starve this consumer — the dead-voice-commands P0. Acquired
        // SYNCHRONOUSLY before the task so a transcript yielded right after this
        // call buffers into the new stream instead of racing the task's startup.
        let stream = service.makeCommandTranscriptStream()
        let task = Task { [weak self] in
            SentryLog.info("voice cmd consumer started", category: .voice)
            var transcriptsSeen = 0
            for await transcript in stream {
                guard let self, !Task.isCancelled else { break }
                transcriptsSeen += 1
                await self.handleCommandTranscript(transcript)
            }
            // Field-proof of the fix: the old bug showed as an immediate exit
            // with transcriptsSeen=0 right after every start.
            SentryLog.info(
                "voice cmd consumer exited",
                category: .voice,
                attributes: ["transcriptsSeen": transcriptsSeen, "cancelled": Task.isCancelled]
            )
        }
        taskBag.add(task, key: .commandListener)
        startCommandSpeechConsumer()
        startCommandLevelFeed()
    }

    /// #263.5 (founder 2026-12-14, car test: "while I speak a command nothing
    /// reacts"): the orb of every listening voice button follows the listener's
    /// own mic level, smoothed like the recording button's. While the app
    /// speaks, or an answer is recorded (that surface has its own meter), the
    /// level is the app's own voice or not this listener's: held at rest.
    private func startCommandLevelFeed() {
        let levels = silenceDetectionService.makeInputLevelStream()
        let meter = inputLevel
        let task = Task { [weak self] in
            for await level in levels {
                guard let self, !Task.isCancelled else { break }
                meter.ingest(self.isPlayingTTS() || self.isRecordingActive ? 0 : Double(level.normalized))
            }
        }
        taskBag.add(task, key: .commandInputLevel)
    }

    /// #122 follow-up (TF 2026-10-07, founder: no feedback that the app heard a
    /// command), #208.7: feed the VAD's speech edges into the "hearing" and
    /// "processing" cues —
    /// from their OWN channel, never the silence channel the answer recording's
    /// auto-stop consumes (a channel serves one consumer).
    private func startCommandSpeechConsumer() {
        let events = silenceDetectionService.makeSpeechActivityStream()
        let task = Task { [weak self] in
            for await event in events {
                guard let self, !Task.isCancelled else { break }
                self.noteSpeechActivity(event)
            }
        }
        taskBag.add(task, key: .commandSpeechEvents)
    }

    /// Stop the consumer loop and reset the capture phase to idle.
    func stopCommandConsumer() {
        taskBag.cancel(.commandListener)
        taskBag.cancel(.commandSpeechEvents)
        taskBag.cancel(.commandInputLevel)
        inputLevel.reset()
        flushUtteranceLog(screen: currentCommandScreen, outcome: "listenerStopped") // #208.7
        closeCommandWindowReport()
        // #208.7: a listener kept up through a read is gone — nothing may
        // start a new one under the clip (`mayCaptureAudio`).
        endQuestionRead()
        applyCaptureEvent(.reset)
        // A torn-down listener will never deliver the final that would have
        // ended the utterance, so the latch must not survive it (#119).
        endUtterance()
        clearUnfiredCommandHeard()
    }
}
