//
//  HomeVoicePermissionTests.swift
//  HangsTests
//
//  #257.4 — turning "Voice" on at Home asks for the microphone and speech
//  recognition behind the app's own explanation. Every way it can end leaves
//  the player with a result: voice on, or voice off with a line that says why
//  and, when iOS will not ask again, a way to Settings.
//

import Foundation
@testable import Hangs
import Testing

@MainActor
private struct Rig {
    let audio = MockAudioService()
    let speech = MockSilenceDetectionService()
    let analytics = MockAnalyticsClient()
    let permission: HomeVoicePermission

    init(mic: MicrophonePermissionStatus, recognition: VoiceCommandAvailability) {
        let analytics = analytics
        audio.micPermissionStatus = mic
        speech.commandAvailability = recognition
        permission = HomeVoicePermission(audio: audio, speech: speech) {
            analytics.track($0, sessionId: nil)
        }
    }

    /// Runs the request while the explanation is up and answers it.
    func request(answering answer: (HomeVoicePermission) -> Void) async -> Bool {
        let task = Task { await permission.requestVoiceOn() }
        await pumpUntil({ permission.isExplaining }, "the explanation never came up")
        answer(permission)
        return await task.value
    }
}

@MainActor
struct HomeVoicePermissionTests {
    @Test("Both asked: continue raises both system prompts and voice turns on")
    func bothGranted() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        let on = await rig.request { $0.confirmExplanation() }
        #expect(on)
        #expect(rig.audio.micPermissionRequestCount == 1)
        #expect(rig.speech.enableCommandsCallCount == 1)
        #expect(rig.permission.notice == nil)
        #expect(!rig.permission.isExplaining)
        #expect(rig.analytics.events == [
            .homeVoiceExplanation(outcome: .shown),
            .homeVoiceExplanation(outcome: .continued),
            .micPermissionAsked(source: .homeVoice, granted: true),
            .voiceCommandsTurnedOn(source: .homeVoice, result: .granted),
        ])
    }

    @Test("Not now: no system prompt is raised, voice stays off, a calm line shows")
    func notNow() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        let on = await rig.request { $0.declineExplanation() }
        #expect(!on)
        #expect(rig.audio.micPermissionRequestCount == 0)
        #expect(rig.speech.enableCommandsCallCount == 0)
        #expect(rig.permission.notice == .declined)
        #expect(rig.analytics.events.last == .homeVoiceExplanation(outcome: .notNow))
    }

    @Test("Microphone refused in the system prompt: off, Settings offered, speech never asked")
    func microphoneRefused() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        rig.audio.micPermissionResult = false
        let on = await rig.request { $0.confirmExplanation() }
        #expect(!on)
        #expect(rig.permission.notice == .needsSettings)
        #expect(rig.speech.enableCommandsCallCount == 0)
        #expect(rig.analytics.events.contains(.micPermissionAsked(source: .homeVoice, granted: false)))
    }

    @Test("Speech recognition refused after the microphone was granted: off, Settings offered")
    func recognitionRefused() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        rig.speech.enableCommandsGrants = false
        let on = await rig.request { $0.confirmExplanation() }
        #expect(!on)
        #expect(rig.permission.notice == .needsSettings)
        #expect(rig.analytics.events.contains(.voiceCommandsTurnedOn(source: .homeVoice, result: .denied)))
    }

    @Test("Only what is undecided is asked: microphone already granted asks speech alone")
    func onlyRecognitionAsked() async {
        let rig = Rig(mic: .granted, recognition: .permissionNeeded)
        let on = await rig.request { $0.confirmExplanation() }
        #expect(on)
        #expect(rig.audio.micPermissionRequestCount == 0)
        #expect(rig.speech.enableCommandsCallCount == 1)
    }

    @Test("Denied earlier: iOS will not ask again, so no sheet, Settings offered at once")
    func deniedEarlier() async {
        for rig in [
            Rig(mic: .denied, recognition: .ready),
            Rig(mic: .granted, recognition: .permissionDenied),
        ] {
            let on = await rig.permission.requestVoiceOn()
            #expect(!on)
            #expect(!rig.permission.isExplaining)
            #expect(rig.permission.notice == .needsSettings)
            #expect(rig.analytics.events.isEmpty)
        }
    }

    @Test("Already granted: voice just turns on, nothing is shown or asked")
    func alreadyGranted() async {
        let rig = Rig(mic: .granted, recognition: .ready)
        let on = await rig.permission.requestVoiceOn()
        #expect(on)
        #expect(!rig.permission.isExplaining)
        #expect(rig.permission.notice == nil)
        #expect(rig.audio.micPermissionRequestCount == 0)
        #expect(rig.speech.enableCommandsCallCount == 0)
        #expect(rig.analytics.events.isEmpty)
    }

    @Test("A new try clears the old line, and switching voice off clears it too")
    func noticeClears() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        _ = await rig.request { $0.declineExplanation() }
        #expect(rig.permission.notice == .declined)
        rig.permission.clearNotice()
        #expect(rig.permission.notice == nil)
        let on = await rig.request { $0.confirmExplanation() }
        #expect(on)
        #expect(rig.permission.notice == nil)
    }

    @Test("A second tap while the explanation is up does not stack a second one")
    func secondTapIgnored() async {
        let rig = Rig(mic: .undetermined, recognition: .permissionNeeded)
        let first = Task { await rig.permission.requestVoiceOn() }
        await pumpUntil({ rig.permission.isExplaining }, "the explanation never came up")
        #expect(await rig.permission.requestVoiceOn() == false)
        rig.permission.confirmExplanation()
        #expect(await first.value)
        #expect(rig.analytics.events(named: "home_voice_explanation").count == 2)
    }
}
