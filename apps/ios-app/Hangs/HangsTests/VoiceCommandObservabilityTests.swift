//
//  VoiceCommandObservabilityTests.swift
//  HangsTests
//
//  Issue #96 P2 — voice-command observability. Covers the founder-facing pieces
//  added on top of the #77 listener: the master Settings toggle (gates the whole
//  command window), the on-screen "LISTENING FOR COMMANDS" indicator hint (the
//  words shown per screen), the release diagnostics (last recognized command),
//  and the persisted-settings backward-compat for the re-introduced toggle.
//
//  The Apple recognizer is MOCKED (SpeechAnalyzer can't run headlessly), exactly
//  as in CommandListenerTests — these assert the view-model + lexicon logic.
//

import ConcurrencyExtras
import Foundation
@testable import Hangs
import Testing

@MainActor
private func makeVM(
    silence: MockSilenceDetectionService = MockSilenceDetectionService()
) -> (QuizViewModel, MockSilenceDetectionService, MockAudioService) {
    let audio = MockAudioService()
    let vm = QuizViewModel(
        networkService: Fixtures.makeFullMockNetwork(),
        audioService: audio,
        persistenceStore: MockPersistenceStore(),
        silenceDetectionService: silence
    )
    vm.currentSession = Fixtures.makeActiveSession()
    vm.currentQuestion = Fixtures.makeQuestion()
    return (vm, silence, audio)
}

@MainActor
private func makeResultState() -> QuizState {
    .showingResult(
        question: Fixtures.makeQuestion(),
        evaluation: Evaluation(
            userAnswer: "x", result: .correct, points: 1.0,
            correctAnswer: "x", questionId: "q_001", explanation: nil
        )
    )
}

@Suite("Voice command observability (#96 P2)")
@MainActor
struct VoiceCommandObservabilityTests {
    // MARK: - Indicator hint copy

    /// #174: the hint names exactly the words printed on the screen's buttons
    /// (Again) — one vocabulary, seen and heard. The no-answer sheet names
    /// ITS words (repeat / again / next), not Confirm; #243.5: the answer
    /// sheet no longer offers "a new answer".
    @Test("lexicon hint names the valid words for each screen")
    func lexiconHints() {
        #expect(VoiceCommandLexicon.hint(on: .question) == #"Say "answer" or "next""#)
        // #243.5: "again" is all the answer sheet listens for.
        #expect(VoiceCommandLexicon.hint(on: .confirmation) == #"Say "again""#)
        // #243.4: the no-answer sheet also leads back to the question.
        #expect(VoiceCommandLexicon.hint(on: .noAnswer) == #"Say "repeat", "again" or "next""#)
    }

    @Test("commandListenerHint is nil until listening, then names the screen's words")
    func hintTracksListeningWindow() async {
        let (vm, _, _) = makeVM()
        vm.quizState = .askingQuestion
        #expect(vm.commandListenerHint == nil, "not listening yet → no indicator")

        await vm.audioDeviceState.startSilenceDetectionListening() // arms the consumer → .listening
        #expect(vm.voiceCommandCoordinator.commandCapturePhase == .listening)
        #expect(vm.commandListenerHint == #"Say "answer" or "next""#)

        // Moving to the confirmation sheet swaps the words shown.
        vm.quizState = .processing
        #expect(vm.commandListenerHint == #"Say "again""#)

        // Tearing the listener down hides the indicator.
        vm.audioDeviceState.stopSilenceDetectionListening()
        #expect(vm.commandListenerHint == nil)
    }

    /// #189 (founder feedback 2026-09-29, TF build 6310b647): right after the
    /// confirmation sheet opens the listener is torn down for the answer
    /// read-back and takes up to ~4 s (TTS, playback, engine restart) to come
    /// back — `commandListenerHint` stays nil for that whole gap, which is what
    /// made the "Počúvam" pill vanish. `sheetListenerState` must cover it:
    /// `.readingBack` (with its own non-nil hint words) until the listener
    /// reports live, then `.listening`.
    @Test("sheetListenerState is readingBack until the listener is live, then listening")
    func sheetListenerStateCoversTheReadBackGap() async {
        let (vm, _, _) = makeVM()
        vm.quizState = .processing
        #expect(vm.sheetListenerState == .readingBack, "sheet is up, listener not armed yet")
        #expect(vm.sheetAgainState == .idle, "Again stays a plain button during the read-back gap")

        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.voiceCommandCoordinator.commandCapturePhase == .listening)
        #expect(vm.sheetListenerState == .listening)
        #expect(vm.sheetAgainState == .listening, "Again carries the listening state once the window is live")
    }

    @Test("indicator stays hidden when the recognizer is unavailable (never lies)")
    func hintHiddenWhenRecognizerUnavailable() async {
        let (vm, silence, _) = makeVM()
        let mock = silence
        mock.commandAvailability = .unavailable(reason: "assets missing")
        // Availability now mirrors through an async stream — wait for the VM to
        // observe it before asserting on the derived hint.
        await pumpUntil({ vm.commandAvailability == .unavailable(reason: "assets missing") },
                        "availability mirror did not pick up the unavailable state")

        vm.quizState = .askingQuestion
        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.voiceCommandCoordinator.commandCapturePhase == .listening, "the consumer still arms")
        #expect(vm.commandListenerHint == nil, "but the cue must not claim to be listening")
    }

    // The bug this fixes: on a fresh install the en-US model installs
    // asynchronously; Home arms the listener while availability is still
    // `.installingAssets`, so the indicator is (correctly) hidden. When the
    // install completes the service flips to `.ready` — but that was a plain,
    // non-observable property, so SwiftUI never re-rendered and the
    // "LISTENING FOR COMMANDS" bar stayed hidden even though commands then
    // worked. The observable mirror must pick up the mid-session flip so the
    // hint (nil → shown) reacts live.
    @Test("a mid-session .ready flip updates the observed availability and reveals the hint")
    func availabilityReadyFlipRevealsHint() async {
        let (vm, silence, _) = makeVM()
        let mock = silence

        // Fresh-install: still installing → listener arms, indicator hidden.
        mock.commandAvailability = .installingAssets
        await pumpUntil({ vm.commandAvailability == .installingAssets },
                        "mirror did not observe the installing state")

        vm.quizState = .askingQuestion
        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.voiceCommandCoordinator.commandCapturePhase == .listening)
        #expect(vm.commandListenerHint == nil, "installing → the cue must not claim to be listening yet")

        // Model install completes asynchronously → service flips to .ready.
        mock.commandAvailability = .ready
        await pumpUntil({ vm.commandAvailability == .ready },
                        "the observable mirror did not pick up the .ready flip")
        #expect(vm.commandListenerHint == #"Say "answer" or "next""#, "ready → the hint must now appear")
    }

    // MARK: - Master toggle

    @Test("master toggle off → no command window on any screen (buttons only)")
    func masterToggleGatesWindow() {
        let (vm, _, _) = makeVM()
        vm.settings.voiceCommandsEnabled = false
        for state in [QuizState.idle, .askingQuestion, .processing, makeResultState()] {
            vm.quizState = state
            #expect(vm.voiceCommandCoordinator.currentCommandScreen == nil, "toggle off must close the window in every state")
        }
        // Re-enabling restores the normal mapping.
        vm.settings.voiceCommandsEnabled = true
        vm.quizState = .askingQuestion
        #expect(vm.voiceCommandCoordinator.currentCommandScreen == .question)
    }

    /// WHY (#224, founder TF 2026-11-02): Home starts with its button and the
    /// result advances with its button / countdown. A listener there only
    /// confused (and held the mic open); it must never arm with voice commands ON.
    @Test("Home and the single-player result never open a command window")
    func homeAndResultNeverListen() {
        let (vm, _, _) = makeVM()
        vm.settings.voiceCommandsEnabled = true
        for state in [QuizState.idle, makeResultState()] {
            vm.quizState = state
            #expect(vm.voiceCommandCoordinator.currentCommandScreen == nil, "\(state) must not listen")
        }
    }

    @Test("disabling the toggle tears down an already-armed listener")
    func toggleTearsDownArmed() async {
        let (vm, silence, _) = makeVM()
        let mock = silence

        vm.quizState = .askingQuestion
        await vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(mock.isListening == true)

        vm.settings.voiceCommandsEnabled = false
        await vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(mock.isListening == false, "the master toggle must stop the running listener")
    }

    @Test("master toggle off suppresses the indicator even mid-listen")
    func toggleOffSuppressesHint() async {
        let (vm, _, _) = makeVM()
        vm.quizState = .askingQuestion
        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.commandListenerHint != nil)

        vm.settings.voiceCommandsEnabled = false
        #expect(vm.commandListenerHint == nil, "toggle off closes the window → no hint")
    }

    // MARK: - Release diagnostics

    @Test("recognizing a command records it for the diagnostics row")
    func lastRecognizedCommandRecorded() async {
        await withMainSerialExecutor {
            let (vm, silence, _) = makeVM()
            let mock = silence
            #expect(vm.lastRecognizedCommand == nil)

            vm.quizState = .askingQuestion
            await vm.audioDeviceState.startSilenceDetectionListening()
            mock.simulateCommandTranscript("answer")
            await pumpUntil({ vm.lastRecognizedCommand != nil }, "no command recorded")

            #expect(vm.lastRecognizedCommand == .answer)
        }
    }

    // MARK: - Drop-log sampling + raw-speech gating

    /// WHY: the producer samples its volatile telemetry to one event per segment
    /// precisely because volatiles arrive on every hypothesis change. The consumer
    /// logged one event per transcript at every drop exit, so a drive with the
    /// radio on reproduced the exact volume the producer's sampling was written to
    /// avoid — and the events crowded out are the "voice cmd matched"/`sincePrevMs`
    /// ones that are the only field confirmation of the off-device measurement.
    @Test("only the first volatile of an utterance may spend a drop-log event")
    func dropLogSamplesVolatilesPerUtterance() {
        let (vm, _, _) = makeVM()
        let coordinator = vm.voiceCommandCoordinator

        #expect(coordinator.shouldLogDroppedTranscript(isFinal: false), "first volatile is the sample")
        #expect(coordinator.shouldLogDroppedTranscript(isFinal: false) == false, "every later volatile is dropped silently")
        #expect(coordinator.shouldLogDroppedTranscript(isFinal: false) == false)
        #expect(coordinator.shouldLogDroppedTranscript(isFinal: true), "a final is low-frequency — always logged")

        // The final ended the utterance, so the next one gets its own sample.
        coordinator.endUtterance()
        #expect(coordinator.shouldLogDroppedTranscript(isFinal: false), "the next utterance is sampled afresh")
    }

    /// WHY (#185 3.5, founder 2026-09-24): commands that did not fire could not
    /// be debugged from Sentry, because only the text LENGTH was logged — so
    /// With the gate off, drop logs carry metadata only (the no-raw-speech
    /// rule of Logging.swift). Since #207 (207.23) the gate is off in every
    /// build, TestFlight included; the Settings switch has no say either way.
    @Test("drop logs never carry what was heard")
    func dropLogTextFollowsBuildChannel() {
        let (vm, _, _) = makeVM()
        let coordinator = vm.voiceCommandCoordinator
        let heard = CommandTranscript(text: "Start now", isFinal: true, alternatives: ["star now"])

        let appStore = coordinator.droppedTranscriptAttributes(
            heard, normalized: "start now", tokens: 2, sincePrevMs: 420, logsText: false
        )
        #expect(appStore["text"] == nil, "an App Store build must never upload what the driver said")
        #expect(appStore["alternatives"] == nil)
        #expect(appStore["len"] as? Int == 9, "the metadata that makes the event triageable stays")
        #expect(appStore["sincePrevMs"] as? Int == 420)

        let testFlight = coordinator.droppedTranscriptAttributes(
            heard, normalized: "start now", tokens: 2, sincePrevMs: 420, logsText: true
        )
        #expect(testFlight["text"] as? String == "Start now", "raw recognizer text, diacritics and all")
        #expect(testFlight["alternatives"] as? String == "star now")

        #expect(VoiceCommandCoordinator.heardTextAttributes("stop", enabled: false).isEmpty)
        #expect(VoiceCommandCoordinator.heardTextAttributes("stop", enabled: true)["text"] as? String == "stop")
        // #207 (207.23): the gate is off in every build, TestFlight included,
        // because the privacy policy does not cover speech text in Sentry.
        #expect(VoiceCommandCoordinator.logsHeardText == false)
    }

    // MARK: - Persisted settings backward-compat

    @Test("voiceCommandsEnabled defaults to true when absent from persisted settings")
    func settingsDefaultsWhenAbsent() throws {
        // A pre-#96 blob with none of the newer keys must still decode, ON.
        let json = """
        {"language":"en","audioMode":"media","numberOfQuestions":10,
         "difficulty":"medium","autoAdvanceDelay":8,"answerTimeLimit":30}
        """
        let decoded = try JSONDecoder().decode(QuizSettings.self, from: Data(json.utf8))
        #expect(decoded.voiceCommandsEnabled == true)
    }

    @Test("voiceCommandsEnabled survives an encode/decode round-trip")
    func settingsRoundTrip() throws {
        var settings = QuizSettings.default
        settings.voiceCommandsEnabled = false
        let data = try JSONEncoder().encode(settings)
        let decoded = try JSONDecoder().decode(QuizSettings.self, from: data)
        #expect(decoded.voiceCommandsEnabled == false)
    }
}
