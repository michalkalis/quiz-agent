//
//  AudioDeviceState.swift
//  Hangs
//
//  Audio device management + the shared silence-detection choke points.
//  TTS/feedback playback lives in AudioDeviceState+Playback.swift.
//

import Combine
import Foundation
import os

/// The audio slice of the quiz flow as its own child object (#113 T2,
/// decision 1 — the de-facto 5th sub-object): input-device management
/// (AudioDevicePickerView), audio-mode switching, and the
/// `start`/`stopSilenceDetectionListening` choke points every consumer
/// (RecordingCoordinator/VoiceCommandCoordinator/+ScenePhase) funnels through — pulled out
/// before those consumers so later extracts inject them (decision 3).
///
/// The façade (QuizViewModel) owns this child, re-publishes its
/// `objectWillChange`, and re-exposes the slice via permanent forwarding
/// accessors (decision 2) — views never bind it directly. Cross-cluster
/// state (settings, isPlayingQuestionTTS, quizState, timers…) stays
/// façade-resident and is reached ONLY through the injected closures below
/// (decision 4 — a child never holds a back-pointer to the view model).
@MainActor
final class AudioDeviceState: ObservableObject {
    // MARK: - Published State

    /// Sheet presentation state for microphone picker
    @Published var showingMicrophonePicker = false

    /// #185 track C loop brake: the listener was already restarted for a route
    /// change in this listening window (see AudioDeviceState+Route). Cleared by
    /// every stop of the listener.
    var routeRestartedThisWindow = false

    // MARK: - Device State (computed over AudioService)

    /// What the microphone picker lists: the inputs iOS offers right now plus
    /// the Bluetooth devices it only reports on the output route (#200).
    var availableInputDevices: [AudioDevice] {
        AudioDevice.pickerList(
            inputs: audioService.availableInputDevices,
            bluetoothOutputs: audioService.bluetoothOutputDevices
        )
    }

    /// Currently selected input device (nil = automatic)
    var selectedInputDevice: AudioDevice? {
        audioService.currentInputDevice
    }

    /// Display name for current input device
    var currentInputDeviceName: String {
        if let device = audioService.currentInputDevice {
            return device.name
        }
        return String(localized: "Automatic", bundle: .interface, locale: .interface, comment: "Fallback name when no audio input device is selected (iOS picks the best mic)")
    }

    /// Current audio mode, derived from persisted settings
    var selectedAudioMode: AudioMode {
        AudioMode.forId(settings().audioMode) ?? AudioMode.default
    }

    // MARK: - Dependencies (façade-owned service instances, shared)

    let audioService: AudioServiceProtocol
    let networkService: NetworkServiceProtocol
    let silenceDetectionService: SilenceDetectionServiceProtocol
    /// Façade-owned task registry (decision 4 — a register/cancel handle).
    /// Shared so `resetState()`'s blanket `cancelAll()` still covers the
    /// barge-in and question-replay tasks exactly as before the extraction.
    let taskBag: TaskBag
    /// #186 step 1: attempt owner (shared like `taskBag`) — the question
    /// read-out tail proves its question is still the one on screen.
    let attemptLedger: AttemptLedger

    /// #186 step 2: the question read-out (initial read or replay) that owns
    /// `isPlayingQuestionTTS`. A read superseded by a newer one must not
    /// clear the flag or re-arm the listener under the newer read.
    var questionReadOutGeneration = 0

    /// #200: the read-out (its generation) a quiz pause is holding, nil when
    /// none. Keyed by generation so a hold the pause never released (answering
    /// also ends a pause) can never silence a later read.
    var heldQuestionReadOut: Int?

    /// #263.8: the read-out diagnostic (`AudioDeviceState+Readout`); `nil`
    /// records nothing. The façade sets it; off by default even when set.
    var readoutRecorder: ReadoutRecorder?

    // MARK: - Injected façade closures (decision 4 — scoped reads/writes, never a vm ref)

    let settings: @MainActor () -> QuizSettings
    /// #192: the running session — its language (a custom pack's own) picks
    /// the command recognizer over the Settings language.
    let currentSession: @MainActor () -> QuizSession?
    let setAudioMode: @MainActor (String) -> Void
    let setPreferredInputDeviceId: @MainActor (String?) -> Void
    /// The quiz mute every playback guard in this child reads (#208: the
    /// persisted preference both the header button and Settings write).
    let isMuted: @MainActor () -> Bool
    let setMuted: @MainActor (Bool) -> Void
    let isAskingQuestion: @MainActor () -> Bool
    /// #185: an answer is being recorded or sent — no question replay then.
    let isAnswerInProgress: @MainActor () -> Bool
    let isRerecording: @MainActor () -> Bool
    let isPlayingQuestionTTS: @MainActor () -> Bool
    /// #149: the ONE capture predicate — may the engine / input tap be live at
    /// all (foreground, no TTS, no recording, quiz not torn down, and the
    /// Settings master switch on)? Injected as a closure, so this child gains
    /// no dependency on VoiceCommandCoordinator, which owns the policy.
    let mayCaptureAudio: @MainActor () -> Bool
    /// #149: whether the command WINDOW is open on top of capture — the only
    /// thing that decides if the command consumer is armed. Deliberately
    /// separate from `mayCaptureAudio` so the screen map can never take the
    /// microphone (or barge-in) with it.
    let isCommandWindowOpen: @MainActor () -> Bool
    /// #189 H2: a batch answer recording is live and records through the
    /// shared engine (#184) — a listener start it adopted mid-flight must
    /// survive the capture gate below. False on the realtime path, whose own
    /// engine must never run beside this one (#64), and while paused.
    let answerRecordingOwnsListener: @MainActor () -> Bool
    let setPlayingQuestionTTS: @MainActor (Bool) -> Void
    /// Feedback-TTS twin of the flag above — closes the command window while the
    /// result feedback plays so the recognizer can't hear it (#119).
    let setPlayingFeedbackTTS: @MainActor (Bool) -> Void
    let currentQuestionAudioUrl: @MainActor () -> String?
    let setCurrentQuestionAudioUrl: @MainActor (String?) -> Void
    let setErrorMessage: @MainActor (String) -> Void
    /// Barge-in fan-out target — recording/timer orchestration stays façade-resident.
    let onBargeIn: @MainActor () async -> Void
    let startCommandConsumer: @MainActor () -> Void
    let stopCommandConsumer: @MainActor () -> Void
    /// `true` (#208): nothing read the question aloud — a silent reading pause first.
    let startThinkingTimeCountdown: @MainActor (_ afterSilentRead: Bool) -> Void
    /// #208.7 (VoiceCommandCoordinator+Reading): a question read is about to
    /// play — `true` when the live listener stays up through it.
    let beginQuestionRead: @MainActor () -> Bool
    /// #208.7: the read is over; the kept listener judges speech again.
    let endQuestionRead: @MainActor () -> Void
    /// #208.7: the listener was kept up for the read in progress.
    let isListenerKeptThroughRead: @MainActor () -> Bool
    /// The think line plays right after this read and brings the listener up
    /// after itself, so the read's tail leaves the mic down (founder, TF b92:
    /// a long pause before "Think." came from arming the listener only to
    /// tear it down again for the line).
    let thinkLineFollowsRead: @MainActor () -> Bool
    /// The question read failed twice: the driver heard nothing (analytics).
    let questionReadFailed: @MainActor () -> Void
    /// #267: the question was read (or replayed) to its end.
    let questionHeard: @MainActor () -> Void
    /// #267: the read failed for good; `true` when the question made way for
    /// another one, so nothing more happens here.
    let replaceUnheardQuestion: @MainActor () async -> Bool

    // MARK: - Initialization

    init(
        audioService: AudioServiceProtocol,
        networkService: NetworkServiceProtocol,
        silenceDetectionService: SilenceDetectionServiceProtocol,
        taskBag: TaskBag,
        attemptLedger: AttemptLedger,
        settings: @escaping @MainActor () -> QuizSettings,
        currentSession: @escaping @MainActor () -> QuizSession?,
        setAudioMode: @escaping @MainActor (String) -> Void,
        setPreferredInputDeviceId: @escaping @MainActor (String?) -> Void,
        isMuted: @escaping @MainActor () -> Bool,
        setMuted: @escaping @MainActor (Bool) -> Void,
        isAskingQuestion: @escaping @MainActor () -> Bool,
        isAnswerInProgress: @escaping @MainActor () -> Bool,
        isRerecording: @escaping @MainActor () -> Bool,
        isPlayingQuestionTTS: @escaping @MainActor () -> Bool,
        mayCaptureAudio: @escaping @MainActor () -> Bool,
        isCommandWindowOpen: @escaping @MainActor () -> Bool,
        answerRecordingOwnsListener: @escaping @MainActor () -> Bool,
        setPlayingQuestionTTS: @escaping @MainActor (Bool) -> Void,
        setPlayingFeedbackTTS: @escaping @MainActor (Bool) -> Void,
        currentQuestionAudioUrl: @escaping @MainActor () -> String?,
        setCurrentQuestionAudioUrl: @escaping @MainActor (String?) -> Void,
        setErrorMessage: @escaping @MainActor (String) -> Void,
        onBargeIn: @escaping @MainActor () async -> Void,
        startCommandConsumer: @escaping @MainActor () -> Void,
        stopCommandConsumer: @escaping @MainActor () -> Void,
        startThinkingTimeCountdown: @escaping @MainActor (_ afterSilentRead: Bool) -> Void,
        beginQuestionRead: @escaping @MainActor () -> Bool = { false },
        endQuestionRead: @escaping @MainActor () -> Void = {},
        isListenerKeptThroughRead: @escaping @MainActor () -> Bool = { false },
        thinkLineFollowsRead: @escaping @MainActor () -> Bool = { false },
        questionReadFailed: @escaping @MainActor () -> Void = {},
        questionHeard: @escaping @MainActor () -> Void = {},
        replaceUnheardQuestion: @escaping @MainActor () async -> Bool = { false }
    ) {
        self.audioService = audioService
        self.networkService = networkService
        self.silenceDetectionService = silenceDetectionService
        self.taskBag = taskBag
        self.attemptLedger = attemptLedger
        self.settings = settings
        self.currentSession = currentSession
        self.setAudioMode = setAudioMode
        self.setPreferredInputDeviceId = setPreferredInputDeviceId
        self.isMuted = isMuted
        self.setMuted = setMuted
        self.isAskingQuestion = isAskingQuestion
        self.isAnswerInProgress = isAnswerInProgress
        self.isRerecording = isRerecording
        self.isPlayingQuestionTTS = isPlayingQuestionTTS
        self.mayCaptureAudio = mayCaptureAudio
        self.isCommandWindowOpen = isCommandWindowOpen
        self.answerRecordingOwnsListener = answerRecordingOwnsListener
        self.setPlayingQuestionTTS = setPlayingQuestionTTS
        self.setPlayingFeedbackTTS = setPlayingFeedbackTTS
        self.currentQuestionAudioUrl = currentQuestionAudioUrl
        self.setCurrentQuestionAudioUrl = setCurrentQuestionAudioUrl
        self.setErrorMessage = setErrorMessage
        self.onBargeIn = onBargeIn
        self.startCommandConsumer = startCommandConsumer
        self.stopCommandConsumer = stopCommandConsumer
        self.startThinkingTimeCountdown = startThinkingTimeCountdown
        self.beginQuestionRead = beginQuestionRead
        self.endQuestionRead = endQuestionRead
        self.isListenerKeptThroughRead = isListenerKeptThroughRead
        self.thinkLineFollowsRead = thinkLineFollowsRead
        self.questionReadFailed = questionReadFailed
        self.questionHeard = questionHeard
        self.replaceUnheardQuestion = replaceUnheardQuestion
    }

    /// T7 unified reset model: clears this child's own scoped device-UI state.
    /// Not yet wired — the façade's `resetState`/`transition` invokes this once
    /// T7 (S6b) wires the per-child `reset()` calls.
    func reset() {
        showingMicrophonePicker = false
        heldQuestionReadOut = nil
    }

    // MARK: - Silence Detection Choke Points

    /// Start listening for silence events and barge-in during question playback.
    /// Safe to call multiple times (the service itself no-ops if already listening).
    ///
    /// #149: this is the SINGLE place that decides whether the mic may be
    /// armed. Every caller — the playback tails, the mute path, the no-audio
    /// quiz start, and the window-aware sync path — funnels through here and
    /// carries no conditions of its own; before this, four of the five tails
    /// re-armed the input tap without ever asking, so the Settings "Voice
    /// commands" toggle behaved as a routing filter instead of a capture
    /// switch and a tail resuming after the quiz ended started the engine on a
    /// deactivated session.
    func startSilenceDetectionListening() async {
        let service = silenceDetectionService

        // The one capture gate. Covers backgrounded (the post-TTS tail fires
        // after background TTS finishes; `.active` re-arms via
        // syncCommandListenerWindow), TTS, recording, a torn-down quiz, and the
        // master switch.
        guard mayCaptureAudio() else { return }

        // #208.7: a listener kept up through the question read is never
        // re-armed under it — re-minting the consumer streams would drop a
        // command said in that instant.
        if service.isListening, isListenerKeptThroughRead() { return }

        // #188 G7: while the user has not decided, no listener may be the first
        // to touch the mic (iOS would prompt implicitly, at a random moment).
        // The quiz start asks explicitly; the next window sync arms this.
        guard audioService.microphonePermissionStatus != .undetermined else { return }

        // #175: the recognizer follows the quiz language. Resolved here — the
        // one window-start choke point — so a language change in Settings
        // lands on the next window, never mid-window. Suspends (asset
        // download on a first switch), so the capture gate is re-checked.
        // #192: a custom pack session runs in the pack's language.
        await service.setCommandEngine(
            .forQuizLanguage(currentSession()?.language ?? settings().language)
        )
        guard mayCaptureAudio() else { return }

        // #185 track C: a fresh engine decides voice processing from the output
        // route, so the route must be the session's own — not the `.voiceChat`
        // left by an engine torn down outside the stop choke point (the
        // realtime answer engine, feedback dictation, a failed start). No
        // listener engine is up here; no-op when nothing drifted.
        if !service.isListening, !service.isStartingListening {
            audioService.restoreSessionAfterVoiceProcessing()
        }
        await service.startListening()

        // RE-VALIDATE AFTER THE SUSPENSION — a synchronous stop cannot cancel
        // this call. `startListening()` suspends at
        // `SpeechAnalyzer.bestAvailableAudioFormat` while the service's
        // `audioEngine` is still nil, so a `stopSilenceDetectionListening()`
        // landing in that window has nothing to tear down; this call then resumes,
        // installs the tap and starts an engine nobody asked for. (#100.4's
        // `shouldStartEngine` identity check only covers the LATER 50 ms settle
        // sleep, by which point the engine is tracked.)
        //
        // Reachable on the MCQ-voice path: `startStreamingRecording` tears the
        // shared engine down for the ElevenLabs stream and `submitMCQAnswer` never
        // re-arms it, so the engine is DOWN when `handleAnswerResponse` fires
        // `refreshCommandWindow()` immediately before the feedback-playback Task.
        // Same shape when the feedback tail re-arms inside `proceedToNextQuestion`'s
        // 0.1 s sleep and the next `playQuestionAudio` then tries to stop it.
        // Without this guard the mic goes live under the app's own TTS (#119 root
        // cause #3 — "you said proud answer proud") and the AVAudioEngine +
        // AVPlayer pair the crash notes above warn about run concurrently (#64).
        // Re-evaluates the SAME predicate — a teardown that lands inside the
        // suspension must lose to it, whatever made capture illegal.
        guard mayCaptureAudio() else {
            // #189 H2: the one exception — a batch answer recording that began
            // while this start was in flight has adopted the engine as its
            // recorder (#184). Stopping it here left the answer deaf ("znova"
            // right after the read-back while the sheet's listener was still
            // settling on Bluetooth). No barge-in and no command consumer
            // during a recording; the recording's own stop / interruption /
            // background paths release the engine. Every other reason capture
            // became illegal (TTS, background, `.finished`, a pause, the
            // realtime stream's own engine) still tears it down.
            if answerRecordingOwnsListener() { return }
            stopSilenceDetectionListening()
            return
        }

        // Barge-in: if the user starts speaking during TTS on an external audio
        // route, stop playback and kick off recording immediately.
        // Acquired synchronously (see startCommandConsumer): an event fired right
        // after this call must buffer into the new stream, not race task startup.
        let bargeInStream = service.makeBargeInStream()
        let task = Task { [weak self] in
            for await _ in bargeInStream {
                guard let self, !Task.isCancelled else { break }
                await self.onBargeIn()
            }
        }
        taskBag.add(task, key: .bargeIn)

        // #77 (77.5): the SAME shared engine/transcriber also feeds the English
        // command listener — but the consumer is armed only when the command
        // WINDOW is open (#149). Capture without a window is a legitimate
        // state: barge-in above still runs, the matcher just has no screen to
        // scope to.
        guard isCommandWindowOpen() else { return }
        startCommandConsumer()
    }

    /// Stop silence-detection listening and tear down the barge-in subscription.
    func stopSilenceDetectionListening() {
        // #189 telemetry: every mic teardown in the black box, with the quiz
        // state the ledger stamps and what the engine was doing — a deaf
        // answer then shows WHO took the mic down, and when.
        attemptLedger.record(
            .route,
            "listener.stop",
            silenceDetectionService.isListening ? "live"
                : silenceDetectionService.isStartingListening ? "starting" : "idle"
        )
        taskBag.cancel(.bargeIn)
        stopCommandConsumer()
        silenceDetectionService.stopListening()
        // #185 track C: the engine is gone — undo the `.voiceChat` its voice
        // processing may have left on the session NOW, before the caller plays
        // anything (every TTS path stops the listener first), so the next sound
        // can take the car route again. No-op when nothing drifted.
        audioService.restoreSessionAfterVoiceProcessing()
        routeRestartedThisWindow = false
    }

    /// #263.9: the command window closes for a prompt that runs straight into
    /// the answer (no barge-in, no command consumer), but the engine stays up,
    /// held by the caller, so the answer needs no engine start after the line.
    func closeCommandWindowKeepingEngine() {
        attemptLedger.record(.route, "listener.heldForPrompt")
        taskBag.cancel(.bargeIn)
        stopCommandConsumer()
    }

    // MARK: - Audio Device Management

    /// Toggle audio mode between Call Mode and Media Mode
    func toggleAudioMode() {
        Task {
            let newMode = selectedAudioMode.id == "call"
                ? (AudioMode.forId("media") ?? AudioMode.default)
                : (AudioMode.forId("call") ?? AudioMode.default)

            do {
                try await audioService.switchAudioMode(newMode)
                setAudioMode(newMode.id)

                Logger.audio.info("🔄 Switched to \(newMode.name, privacy: .public)")
                // #200: which inputs iOS offers depends on the mode (a Bluetooth
                // microphone only in call mode) and nothing else republishes them.
                refreshAudioDevices()
            } catch {
                setErrorMessage(String(localized: "Failed to switch audio mode: \(error.localizedDescription)", bundle: .interface, locale: .interface, comment: "Inline error when switching audio output mode fails; placeholder is the underlying error"))

                Logger.audio.error("❌ Error switching audio mode: \(error, privacy: .public)")
            }
        }
    }

    /// Refresh available audio input devices
    func refreshAudioDevices() {
        audioService.refreshAvailableDevices()

        // Try to restore saved preferred device
        if let savedId = settings().preferredInputDeviceId {
            // Check if saved device is still available
            if let device = audioService.availableInputDevices.first(where: { $0.id == savedId }) {
                do {
                    try audioService.setPreferredInputDevice(device)
                    Logger.audio.info("🎤 Restored preferred input device: \(device.name, privacy: .public)")
                } catch {
                    Logger.audio.warning("⚠️ Failed to restore preferred input device: \(error, privacy: .public)")
                }
            } else {
                // Saved device not available, keep preference for reconnection
                Logger.audio.info("🎤 Saved input device not available, using automatic")
            }
        }

        republishDeviceLists()
    }

    /// #200: the device lists live in the audio service, which this object
    /// cannot observe; a picker or Settings row already on screen re-reads them
    /// on this signal (after a refresh, a mode toggle or a route change).
    func republishDeviceLists() {
        objectWillChange.send()
    }

    /// Set preferred input device
    /// - Parameter device: Device to use, or nil for automatic selection
    func setPreferredInputDevice(_ device: AudioDevice?) {
        do {
            try audioService.setPreferredInputDevice(device)

            // Persist preference (auto-persisted via $settings sink)
            setPreferredInputDeviceId(device?.id)

            Logger.audio.info("🎤 Set preferred input device: \(device?.name ?? "Automatic", privacy: .public)")
        } catch {
            setErrorMessage(String(localized: "Failed to set audio device: \(error.localizedDescription)", bundle: .interface, locale: .interface, comment: "Inline error when selecting a preferred input device fails; placeholder is the underlying error"))

            Logger.audio.error("❌ Error setting preferred input device: \(error, privacy: .public)")
        }
    }

    /// Fail-loud reporter for TTS audio failures: the quiz deliberately keeps
    /// going without audio, which makes regressions (e.g. the missing bearer on
    /// audio downloads → hard 401) silent. Mirror every real failure to Sentry
    /// so /check-crashes surfaces the next one. Cancellation (barge-in, stop)
    /// is expected flow, not an error.
    nonisolated static func reportAudioFailure(_ error: Error, kind: String) {
        if error is CancellationError || (error as? URLError)?.code == .cancelled { return }
        SentryLog.error("TTS audio failed", category: .audio, attributes: [
            "kind": kind,
            "error": String(describing: error),
        ])
    }
}
