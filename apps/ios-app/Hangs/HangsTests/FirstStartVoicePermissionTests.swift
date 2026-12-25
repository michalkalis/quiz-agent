//
//  FirstStartVoicePermissionTests.swift
//  HangsTests
//
//  Founder 2026-12-20: a new player starts with voice on and a timed game.
//  Nobody tapped the Voice tile then, so the first Start asks for the
//  microphone and speech recognition through the tile's own flow
//  (`HomeVoicePermission`). Why these matter: a refusal must never be a dead
//  end (the game starts, voice off, the tile shows off), and the default must
//  not fire a "voice turned on" event the player did not cause.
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
    let network = Fixtures.makeFullMockNetwork()
    let analytics = MockAnalyticsClient()

    init(mic: MicrophonePermissionStatus, recognition: VoiceCommandAvailability) {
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
        vm.settings.silentMode = false // a new player's default
        vm.settings.quickGame = true
    }
}

@Suite("First Start with voice on by default")
@MainActor
struct FirstStartVoicePermissionTests {
    // WHY: refusing must still let the player play: voice off, game started.
    @Test("Not now on the explanation: the game starts with voice off")
    func notNowStartsWithVoiceOff() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
            #expect(rig.vm.homeVoiceNeedsPermission)
            let started = rig.vm.startFromHome()
            await pumpUntil({ rig.vm.homeVoicePermission.isExplaining }, "the explanation never came up")
            rig.vm.homeVoicePermission.declineExplanation()
            await started?.value

            #expect(rig.vm.settings.silentMode, "the tile shows off")
            #expect(!rig.vm.isHomeVoiceOn)
            #expect(rig.network.createSessionCallCount == 1, "the game still started")
            #expect(rig.audio.micPermissionRequestCount == 0, "nothing was asked behind the player's back")
            #expect(rig.analytics.events(named: "silent_mode_changed").isEmpty, "no event for a switch the player did not make")
        }
    }

    @Test("iOS refuses the microphone: the game starts with voice off")
    func systemRefusalStartsWithVoiceOff() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
            rig.audio.micPermissionResult = false
            let started = rig.vm.startFromHome()
            await pumpUntil({ rig.vm.homeVoicePermission.isExplaining }, "the explanation never came up")
            rig.vm.homeVoicePermission.confirmExplanation()
            await started?.value

            #expect(rig.vm.settings.silentMode)
            #expect(rig.network.createSessionCallCount == 1)
            #expect(rig.vm.homeVoicePermission.notice == .needsSettings, "the tile's line offers Settings")
        }
    }

    // WHY: already refused earlier in iOS Settings: no sheet at all, no waiting.
    @Test("Permission denied earlier: no explanation, the game starts with voice off")
    func deniedEarlier() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .denied, recognition: .permissionDenied)
            let started = rig.vm.startFromHome()
            await started?.value

            #expect(!rig.vm.homeVoicePermission.isExplaining)
            #expect(rig.vm.settings.silentMode)
            #expect(rig.network.createSessionCallCount == 1)
        }
    }

    @Test("Allowed on the explanation: the game starts and voice stays on")
    func grantedKeepsVoiceOn() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
            let started = rig.vm.startFromHome()
            await pumpUntil({ rig.vm.homeVoicePermission.isExplaining }, "the explanation never came up")
            rig.vm.homeVoicePermission.confirmExplanation()
            await started?.value

            #expect(!rig.vm.settings.silentMode)
            #expect(rig.audio.micPermissionRequestCount == 1)
            #expect(rig.network.createSessionCallCount == 1)
        }
    }

    // WHY: players who already allowed voice must not meet any new step.
    @Test("Everything already allowed: Start goes straight on, nothing asked")
    func alreadyAllowed() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .granted, recognition: .ready)
            #expect(!rig.vm.homeVoiceNeedsPermission)
            await rig.vm.startFromHome()?.value
            #expect(!rig.vm.homeVoicePermission.isExplaining)
            #expect(!rig.vm.settings.silentMode)
            #expect(rig.network.createSessionCallCount == 1)
        }
    }

    @Test("Voice off: Start never asks")
    func voiceOffNeverAsks() async {
        await withMainSerialExecutor {
            let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
            rig.vm.settings.silentMode = true
            #expect(!rig.vm.homeVoiceNeedsPermission)
            await rig.vm.startFromHome()?.value
            #expect(!rig.vm.homeVoicePermission.isExplaining)
            #expect(rig.audio.micPermissionRequestCount == 0)
        }
    }
}
