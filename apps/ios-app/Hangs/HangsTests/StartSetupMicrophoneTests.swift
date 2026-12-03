//
//  StartSetupMicrophoneTests.swift
//  HangsTests
//
//  #253 (founder 2026-12-03): in the start setup iOS asks for the microphone
//  only after the app's own explanation. Picking "Audio mode: on" shows it
//  and stays; only the button under it ("Allow Microphone") raises iOS's
//  prompt. A refused microphone keeps the fallback (audio off, Done).
//

@testable import Hangs
import Testing

@Suite("Start setup: the microphone after the explanation")
struct StartSetupMicrophoneTests {
    // WHY: a tap on "Audio mode: on" used to raise iOS's prompt at once,
    // before the player had read why. It must only show the explanation.
    @Test("never asked: Audio on shows the explanation, the tap does not ask or move on")
    func voiceTapExplainsFirst() {
        let mic = StartSetupMicrophone(neverAsked: true)
        #expect(!mic.explains(nil), "nothing to explain before Audio on is picked")
        #expect(!mic.tapMovesOn(.voice), "the tap would skip the explanation")
        #expect(mic.explains(.voice))
        #expect(mic.buttonAsks(.voice), "only the button under the explanation asks")
        #expect(!mic.buttonAsks(nil))
        #expect(mic.tapMovesOn(.quiet), "Audio off needs no microphone")
        #expect(!mic.explains(.quiet))
    }

    // WHY: while iOS's prompt is up the button must not ask a second time,
    // and once answered the explanation is gone.
    @Test("asking, then answered: no second prompt, the explanation leaves")
    func answered() {
        var mic = StartSetupMicrophone(neverAsked: true)
        mic.startAsking()
        #expect(!mic.buttonAsks(.voice))
        #expect(mic.explains(.voice), "the explanation stays while iOS asks")
        mic.answered(granted: true)
        #expect(!mic.explains(.voice))
        #expect(mic.tapMovesOn(.voice))

        var refused = StartSetupMicrophone(neverAsked: true)
        refused.answered(granted: false)
        #expect(refused.phase == .refused)
        #expect(!refused.buttonAsks(.voice), "a refusal is never asked again in the setup")
    }

    // WHY: a player whose microphone iOS already decided moves on with one tap.
    @Test("already decided: a tap on Audio on moves on, no explanation")
    func alreadyDecided() {
        let mic = StartSetupMicrophone(neverAsked: false)
        #expect(mic.tapMovesOn(.voice))
        #expect(!mic.explains(.voice))
        #expect(!mic.buttonAsks(.voice))
    }
}
