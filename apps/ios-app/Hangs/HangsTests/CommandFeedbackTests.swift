//
//  CommandFeedbackTests.swift
//  HangsTests
//
//  #263.5 (founder 2026-12-14, car test): while the player speaks a command
//  nothing reacted, and after it nothing told them whether the app understood.
//  Two guards: the orb of a listening voice button follows the voice (and rests
//  when nothing is heard), and a command that matched nothing answers with a
//  faint buzz, exactly where the amber glow lights and no more often.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Command feedback (#263.5)")
@MainActor
struct CommandFeedbackTests {
    private func makeVM() -> (QuizViewModel, MockEarconPlayer, MockSilenceDetectionService, TestClock<Duration>) {
        let clock = TestClock()
        let silence = MockSilenceDetectionService()
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(clock)
        )
        let earcon = MockEarconPlayer()
        vm.earconPlayer = earcon
        vm.quizState = .askingQuestion
        return (vm, earcon, silence, clock)
    }

    // MARK: - Orb follows the voice

    /// WHY: the founder spoke a command and the orb did not move. A listening
    /// button's level is the measured one; with none it rests, never dead.
    @Test("a listening orb follows the measured level and rests when none is heard")
    func orbLevelFollowsMeasuredAndRests() {
        let rest = QuestionVoiceControls.commandListeningLevel
        #expect(QuestionVoiceControls.orbLevel(measured: 0) == rest, "silence looks calm, not dead")
        #expect(QuestionVoiceControls.orbLevel(measured: 0.05) == rest)
        #expect(QuestionVoiceControls.orbLevel(measured: 0.8) == 0.8, "speech visibly moves the orb")
        #expect(QuestionVoiceControls.orbLevel(measured: 7) == 1)
        #expect(QuestionVoiceControls.orbLevel(measured: 0, rest: 0) == 0, "Home's Start keeps its still look")
    }

    @Test("the command listener feeds its mic level to the buttons, and holds it at rest while the app speaks")
    func listenerFeedsOrbLevel() async {
        let (vm, _, silence, _) = makeVM()
        let meter = vm.commandInputLevel
        vm.voiceCommandCoordinator.startCommandConsumer()
        await Task.yield()
        let loud = InputLevel(db: -20, noiseFloorDb: -50) // 30 dB over the floor: full scale

        for _ in 0 ..< 6 { silence.simulateInputLevel(loud) }
        await pumpUntil({ meter.level > 0.5 }, "the orb must rise with the player's voice")

        // The app's own voice reaches the mic during a read: the orb must not dance to it.
        vm.isPlayingQuestionTTS = true
        for _ in 0 ..< 30 { silence.simulateInputLevel(loud) }
        await pumpUntil({ meter.level == 0 }, "the app's own voice must not move the orb")

        vm.voiceCommandCoordinator.stopCommandConsumer()
        #expect(meter.level == 0, "a stopped listener leaves no level behind")
    }

    // MARK: - The not-understood buzz

    private func miss(_ vm: QuizViewModel, _ words: String = "completely unrelated words") async {
        await vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: words, isFinal: true))
    }

    /// WHY: the founder finished a command and did not know whether the app
    /// had processed it; a miss gets a faint sound, once, where the glow lights.
    @Test("an utterance that matched no command buzzes once, with the amber glow")
    func buzzOnUnmatched() async {
        let (vm, earcon, _, _) = makeVM()
        await miss(vm)
        #expect(vm.voiceCommandCoordinator.voiceFeedbackPhase == .unmatched)
        #expect(earcon.played == [.notUnderstood])
    }

    @Test("a matched command gives the tick, never the buzz")
    func noBuzzOnMatch() async {
        let (vm, earcon, _, _) = makeVM()
        vm.voiceCommandCoordinator.voiceStartOnQuestionEnabled = false
        await vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: "answer", isFinal: true))
        #expect(!earcon.played.contains(.notUnderstood))
        #expect(!earcon.hapticsOnly.contains(.notUnderstood))
    }

    @Test("cabin chatter the glow ignores (filler, volatile hypothesis) stays silent")
    func noBuzzWhereNoGlow() async {
        let (vm, earcon, _, _) = makeVM()
        await miss(vm, "um uh hmm")
        await vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: "some words", isFinal: false))
        #expect(earcon.played.isEmpty && earcon.hapticsOnly.isEmpty)
    }

    @Test("with recording sounds off the buzz is a tap only")
    func silentModeKeepsOnlyTheTap() async {
        let (vm, earcon, _, _) = makeVM()
        vm.settings.recordingSoundsEnabled = false
        await miss(vm)
        #expect(earcon.played.isEmpty)
        #expect(earcon.hapticsOnly == [.notUnderstood])
    }

    @Test("never over the app's own speech")
    func noBuzzWhileAppSpeaks() async {
        let (vm, earcon, _, _) = makeVM()
        vm.isPlayingFeedbackTTS = true
        await miss(vm)
        #expect(earcon.played.isEmpty && earcon.hapticsOnly.isEmpty)
    }

    /// WHY: a car full of talk produces many misses; one buzz per listening
    /// window keeps the cue meaningful (the glow still shows the later ones).
    @Test("at most one buzz per listening window")
    func oneBuzzPerWindow() async {
        let (vm, earcon, _, clock) = makeVM()
        vm.voiceCommandCoordinator.openCommandWindowReport(on: .question)
        await miss(vm, "first unrelated words")
        await clock.advance(by: .seconds(10)) // past the glow's own cooldown
        await miss(vm, "second unrelated words")
        #expect(vm.voiceCommandCoordinator.voiceFeedbackPhase == .unmatched, "the glow itself still lights")
        #expect(earcon.played == [.notUnderstood], "but the buzz played only once: \(earcon.played)")

        vm.voiceCommandCoordinator.closeCommandWindowReport()
        vm.voiceCommandCoordinator.openCommandWindowReport(on: .question) // the next window
        await clock.advance(by: .seconds(10))
        await miss(vm, "third unrelated words")
        #expect(earcon.played == [.notUnderstood, .notUnderstood])
    }
}
