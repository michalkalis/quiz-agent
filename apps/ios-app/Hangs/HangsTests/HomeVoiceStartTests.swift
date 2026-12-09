//
//  HomeVoiceStartTests.swift
//  HangsTests
//
//  #257.5 (founder 2026-12-09): on Home the player can say "Start". Why these
//  matter: the microphone is open on a screen where nobody asked a question,
//  so it must be open ONLY while Voice is on, permissions were already given
//  and Home is really in front; and the word must be the tap, not a shortcut
//  around it (usage limit, consent, kids), exactly once, with no sound.
//

import Clocks
import ConcurrencyExtras
import Foundation
@testable import Hangs
import Testing

@MainActor
private struct Rig {
    let vm: QuizViewModel
    let audio = MockAudioService()
    let speech = MockSilenceDetectionService()
    let network: MockNetworkService
    let analytics = MockAnalyticsClient()
    let earcon = MockEarconPlayer()

    init(voiceOn: Bool = true, mic: MicrophonePermissionStatus = .granted, recognition: VoiceCommandAvailability = .ready,
         configure: (MockNetworkService) -> Void = { _ in })
    {
        network = Fixtures.makeFullMockNetwork(configure: configure)
        audio.micPermissionStatus = mic
        speech.commandAvailability = recognition
        vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: speech,
            clock: AnyClock(TestClock()),
            analytics: analytics
        )
        vm.earconPlayer = earcon
        vm.settings.silentMode = !voiceOn
    }

    /// Home comes to the front (ContentView's report) and the window follows.
    func showHome() async {
        vm.homeVoiceScreen.homeOnScreen = true
        await vm.voiceCommandCoordinator.syncCommandListenerWindow()
    }

    var listensForStart: Bool { vm.voiceCommandCoordinator.currentCommandScreen == .home }
}

@Suite("#257.5 Home hears Start")
@MainActor
struct HomeVoiceStartTests {
    // WHY: an open mic on Home is only acceptable when the player chose voice.
    @Test("Voice off: Home does not listen")
    func voiceOff() async {
        let rig = Rig(voiceOn: false)
        await rig.showHome()
        #expect(!rig.listensForStart)
        #expect(!rig.speech.isListening)
        #expect(rig.vm.homeStartLivingState == .idle, "the button looks and behaves as today")
    }

    @Test("Voice on, permissions given, Home in front: it listens and the button lives")
    func listens() async {
        let rig = Rig()
        await rig.showHome()
        #expect(rig.listensForStart)
        #expect(rig.speech.isListening)
        #expect(rig.speech.commandScreen == .home)
        #expect(rig.vm.homeStartLivingState == .listening)
    }

    // WHY: asking is the Voice tile's job (257.4); this feature must never raise a prompt.
    @Test("Microphone or speech permission missing: no listening and no prompt", arguments: [
        (MicrophonePermissionStatus.undetermined, VoiceCommandAvailability.ready),
        (.denied, .ready),
        (.granted, .permissionNeeded),
        (.granted, .permissionDenied),
    ])
    func permissionMissing(mic: MicrophonePermissionStatus, recognition: VoiceCommandAvailability) async {
        let rig = Rig(mic: mic, recognition: recognition)
        await rig.showHome()
        #expect(!rig.listensForStart)
        #expect(rig.speech.startListeningCallCount == 0)
        #expect(rig.audio.micPermissionRequestCount == 0)
        #expect(rig.speech.enableCommandsCallCount == 0)
    }

    // WHY: a sheet over Home means the player is doing something else; the mic goes down at once.
    @Test("A sheet over Home, the Profile tab or leaving Home stops listening")
    func coveredStopsAtOnce() async {
        let rig = Rig()
        await rig.showHome()
        #expect(rig.speech.isListening)

        rig.vm.homeVoiceScreen.homeSheetUp = true // Home's own sheet (categories…)
        await rig.vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(!rig.listensForStart)
        #expect(!rig.speech.isListening)

        rig.vm.homeVoiceScreen.homeSheetUp = false
        await rig.vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(rig.speech.isListening)

        rig.vm.homeVoiceScreen.homeOnScreen = false // Profile tab, a pushed screen, a root sheet
        await rig.vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(!rig.speech.isListening)
    }

    @Test("Voice switched off while listening: the microphone is released")
    func voiceSwitchedOff() async {
        let rig = Rig()
        await rig.showHome()
        rig.vm.setHomeVoice(false)
        await rig.vm.voiceCommandCoordinator.syncCommandListenerWindow()
        #expect(!rig.speech.isListening)
        #expect(rig.vm.homeStartLivingState == .idle)
    }

    @Test("In the background Home does not listen")
    func background() async {
        let rig = Rig()
        rig.vm.isPhoneSceneForeground = false
        await rig.showHome()
        #expect(!rig.speech.isListening)
    }

    @Test("Kids switch on without a round to play: the start is dead, so nothing listens")
    func kidsWithoutRound() async {
        let rig = Rig()
        rig.vm.familyCatalog = [.kids4to6: [FamilyTopic(key: "family-x", name: "X", roundSize: 6)]]
        rig.vm.selectFamilyBand(.kids7to9) // this band lists nothing: no round
        #expect(rig.vm.isFamilyModeOn)
        #expect(rig.vm.familyRound == nil)
        await rig.showHome()
        #expect(!rig.listensForStart)
    }

    // WHY: the kids' Start has a round behind it; the word must play that round, not a plain quiz.
    @Test("Kids switch on with a round: the word starts the kids' round")
    func kidsRound() async {
        await withMainSerialExecutor {
            let rig = Rig()
            rig.vm.familyCatalog = [.kids7to9: [FamilyTopic(key: "family-lego", name: "LEGO", roundSize: 10)]]
            rig.vm.selectFamilyBand(.kids7to9)
            await rig.showHome()
            #expect(rig.listensForStart)

            await rig.vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: "start", isFinal: true))
            await pumpUntil({ rig.network.createSessionCallCount == 1 }, "the kids' round never started")
            #expect(rig.network.capturedAgeBand == FamilyBand.kids7to9.rawValue)
        }
    }

    // WHY: the word is the Start button; one quiz, one analytics event, no sound.
    @Test("Heard 'start': the quiz starts once, the event is sent, nothing plays")
    func heardStart() async {
        await withMainSerialExecutor {
            let rig = Rig()
            await rig.showHome()

            await rig.vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: "start", isFinal: true))
            await pumpUntil({ rig.vm.quizState != .idle }, "the spoken start never started the quiz")
            await pumpUntil({ rig.network.createSessionCallCount == 1 }, "no session was requested")

            #expect(rig.analytics.events(named: "home_voice_start") == [.homeVoiceStart])
            #expect(rig.earcon.played.isEmpty, "Home never plays an earcon")
            #expect(rig.earcon.hapticsOnly.isEmpty, "...nor buzzes for the word")
        }
    }

    // WHY: the same word twice, or a tap after it, must not start two quizzes.
    @Test("Voice then tap, and a repeated word: one quiz")
    func startsOnce() async {
        await withMainSerialExecutor {
            let rig = Rig()
            await rig.showHome()
            let coordinator = rig.vm.voiceCommandCoordinator

            await coordinator.handleCommandTranscript(CommandTranscript(text: "start", isFinal: true))
            await pumpUntil({ rig.network.createSessionCallCount >= 1 }, "no session was requested")
            _ = rig.vm.startFromHome() // the tap, a moment later
            #expect(rig.vm.startFromHome() == nil, "a second start while one is under way does nothing")
            for _ in 0 ..< 20 {
                await Task.yield()
            }

            #expect(rig.network.createSessionCallCount == 1)
            #expect(rig.analytics.events(named: "home_voice_start").count == 1)
        }
    }

    // WHY: voice must not be a way around the usage limit: it takes the tap's path.
    @Test("Heard 'start' with the free quota used up: the paywall, like the tap")
    func quotaGuardHolds() async {
        await withMainSerialExecutor {
            let rig = Rig { network in
                network.createSessionError = NetworkError.quotaLimitReached(QuotaLimitError(
                    error: "quota_limit_reached", questionsUsed: 30, questionsLimit: 30,
                    resetsAt: "2026-11-01T00:00:00+00:00", upgradeAvailable: true
                ))
            }
            await rig.showHome()

            await rig.vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: "start", isFinal: true))
            await pumpUntil({ rig.vm.showPaywall }, turns: 5000, "the quota wall was skipped by voice")
        }
    }

    // WHY: the recogniser must be off the microphone before the quiz's own audio comes up.
    @Test("A started quiz releases the Home listener at once")
    func releasesTheMicrophone() async {
        await withMainSerialExecutor {
            let rig = Rig()
            await rig.showHome()
            #expect(rig.speech.isListening)
            let stops = rig.speech.stopListeningCallCount

            _ = rig.vm.startFromHome()
            await pumpUntil({ rig.vm.quizState == .startingQuiz || rig.vm.quizState != .idle }, "start never began")

            #expect(rig.speech.stopListeningCallCount > stops, "the Home listener was never released")
            #expect(!rig.listensForStart)
        }
    }

    // WHY: no alert, no dead button: when listening cannot come up, Start is a plain button.
    @Test("The recogniser fails to start: Start works by tap, nothing is shown")
    func recogniserFails() async {
        await withMainSerialExecutor {
            let rig = Rig()
            rig.speech.shouldFailSetup = true
            await rig.showHome()
            #expect(!rig.speech.isListening)
            #expect(rig.vm.errorMessage == nil)

            _ = rig.vm.startFromHome()
            await pumpUntil({ rig.network.createSessionCallCount == 1 }, "the tap did not start the quiz")
            #expect(rig.analytics.events(named: "home_voice_start").isEmpty, "a tap is not a voice start")
        }
    }

    // WHY: while the word is being recognised the orb spreads over the button.
    @Test("Words that resemble 'start' spread the orb; an unrelated sentence does not")
    func spreads() async {
        let rig = Rig()
        await rig.showHome()
        let coordinator = rig.vm.voiceCommandCoordinator

        await coordinator.handleCommandTranscript(CommandTranscript(text: "what is the weather", isFinal: false))
        #expect(rig.vm.homeStartLivingState == .listening)

        await coordinator.handleCommandTranscript(CommandTranscript(text: "star", isFinal: false))
        if case let .recognizing(progress) = rig.vm.homeStartLivingState {
            #expect(progress > 0 && progress < 1)
        } else {
            Issue.record("a near 'start' did not show the recognising state: \(rig.vm.homeStartLivingState)")
        }
    }

    @Test("Said in a sentence it does not start the quiz")
    func sentenceDoesNothing() async {
        let rig = Rig()
        await rig.showHome()
        await rig.vm.voiceCommandCoordinator.handleCommandTranscript(
            CommandTranscript(text: "we should start the car", isFinal: true)
        )
        for _ in 0 ..< 20 {
            await Task.yield()
        }
        #expect(rig.vm.quizState == .idle)
        #expect(rig.network.createSessionCallCount == 0)
    }
}

@Suite("#257.5 the Start word in every language", .serialized)
struct HomeStartLexiconTests {
    // WHY: the word must be what the button says, in each app language.
    @Test("Home takes 'start' only, spelled for each language", arguments: [
        (CommandLanguage.english, "start"), (.slovak, "štart"), (.slovak, "start"), (.czech, "start"), (.ukrainian, "старт"),
    ])
    func word(language: CommandLanguage, spoken: String) {
        #expect(VoiceCommandLexicon.commands(on: .home) == [.start])
        #expect(VoiceCommandMatcher.match(transcript: spoken, on: .home, isFinal: true, language: language) == .start)
    }

    @Test("the other commands are not heard on Home", arguments: CommandLanguage.allCases)
    func othersInert(language: CommandLanguage) {
        for word in ["next", "again", "answer", "repeat", "home", "znova", "далі"] {
            #expect(VoiceCommandMatcher.match(transcript: word, on: .home, isFinal: true, language: language) == nil, "\(word)")
        }
    }

    @Test("'start' is not a command on any quiz screen", arguments: CommandLanguage.allCases)
    func notInTheQuiz(language: CommandLanguage) {
        let spoken = VoiceCommandLexicon.spokenWord(.start, language: language)
        for screen in [VoiceCommandScreen.question, .confirmation, .noAnswer, .error, .setEnd, .result] {
            #expect(VoiceCommandMatcher.match(transcript: spoken, on: screen, isFinal: true, language: language) != .start)
        }
    }

    @Test("every language has a hint and a recogniser bias for Home", arguments: CommandLanguage.allCases)
    func hintAndBias(language: CommandLanguage) {
        #expect(VoiceCommandLexicon.hint(on: .home, language: language).contains(VoiceCommandLexicon.spokenWord(.start, language: language)))
        #expect(!VoiceCommandLexicon.contextualVocabulary(for: language, on: .home).isEmpty)
    }
}
