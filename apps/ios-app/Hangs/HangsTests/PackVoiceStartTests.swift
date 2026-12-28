//
//  PackVoiceStartTests.swift
//  HangsTests
//
//  #117: on a pack screen the player says "Start" and hears THAT pack. Why
//  these matter: a word that starts an ordinary quiz there spends the player's
//  free questions on something they did not ask for, and a word that has to
//  guess between two packs is worse than none. The microphone is open only
//  while the one button is in front, with Home's own conditions.
//

import Clocks
import ConcurrencyExtras
import Foundation
@testable import Hangs
import SwiftUI
import Testing

@MainActor
private struct Rig {
    let vm: QuizViewModel
    let audio = MockAudioService()
    let speech = MockSilenceDetectionService()
    let network: MockNetworkService
    let earcon = MockEarconPlayer()
    let store = MockPersistenceStore()

    init(voiceOn: Bool = true, mic: MicrophonePermissionStatus = .granted, recognition: VoiceCommandAvailability = .ready) {
        network = Fixtures.makeFullMockNetwork()
        audio.micPermissionStatus = mic
        speech.commandAvailability = recognition
        vm = QuizViewModel(
            networkService: network, audioService: audio, persistenceStore: store,
            silenceDetectionService: speech, clock: AnyClock(TestClock())
        )
        vm.earconPlayer = earcon
        vm.settings.silentMode = !voiceOn
    }

    /// A pack screen comes to the front with one visible button.
    func show(_ packId: String?, on screen: PackVoiceScreen) async {
        vm.homeVoiceScreen.packScreen = screen
        offer(packId, on: screen)
        await sync()
    }

    func offer(_ packId: String?, on screen: PackVoiceScreen) {
        let vm = vm
        vm.setPackVoiceTarget(packId.map { id in
            PackVoiceTarget(packId: id) { vm.beginQuizStart(pack: PackPlay(packId: id, questionCount: nil)) }
        }, on: screen)
    }

    func sync() async { await vm.voiceCommandCoordinator.syncCommandListenerWindow() }

    func say(_ word: String) async {
        await vm.voiceCommandCoordinator.handleCommandTranscript(CommandTranscript(text: word, isFinal: true))
    }

    func settle() async {
        for _ in 0 ..< 30 {
            await Task.yield()
        }
    }
}

@Suite("#117 Start on a pack screen")
@MainActor
struct PackVoiceStartTests {
    @Test("Heard 'start': that pack plays, once, without a sound", arguments: [PackVoiceScreen.orderReady, .myPacks])
    func playsTheVisiblePack(screen: PackVoiceScreen) async {
        await withMainSerialExecutor {
            let rig = Rig()
            await rig.show("pack-A", on: screen)
            #expect(rig.speech.isListening)
            #expect(rig.vm.packStartLivingState(on: screen) == .listening)
            #expect(rig.vm.homeStartLivingState == .idle, "Home's Start is not the button the word presses")

            await rig.say("start")
            await rig.say("start")
            await pumpUntil({ rig.network.createSessionCallCount >= 1 }, "the spoken start never started the pack")
            await rig.settle()

            #expect(rig.network.capturedPackId == "pack-A")
            #expect(rig.network.createSessionCallCount == 1)
            #expect(rig.earcon.played.isEmpty && rig.earcon.hapticsOnly.isEmpty)
        }
    }

    // WHY: the order sheet can be opened over My packs; its pack is the one in front.
    @Test("The order sheet over My packs: its pack plays, not the one underneath")
    func sheetOverTheList() async {
        await withMainSerialExecutor {
            let rig = Rig()
            await rig.show("pack-under", on: .myPacks)
            rig.offer("pack-new", on: .orderReady)
            await rig.sync()

            await rig.say("start")
            await pumpUntil({ rig.network.createSessionCallCount == 1 }, "the pack never started")
            #expect(rig.network.capturedPackId == "pack-new")
        }
    }

    // WHY: the button went (scrolled away, sheet, alert, second pack): the
    // microphone goes with it and the word starts nothing at all.
    @Test("No button in front: nothing listens and 'start' starts no quiz", arguments: [PackVoiceScreen.orderReady, .myPacks])
    func buttonGone(screen: PackVoiceScreen) async {
        let rig = Rig()
        await rig.show("pack-A", on: screen)
        rig.offer(nil, on: screen)
        await rig.sync()
        #expect(!rig.speech.isListening)

        await rig.say("start")
        rig.vm.startByVoice()
        await rig.settle()
        #expect(rig.network.createSessionCallCount == 0)
    }

    // WHY: a paywall or another root sheet over the pack; the button is still
    // laid out underneath, but the player is reading something else.
    @Test("Covered by something from the app's root: nothing listens")
    func coveredByRoot() async {
        let rig = Rig()
        await rig.show("pack-A", on: .orderReady)
        rig.vm.homeVoiceScreen.packScreen = nil
        await rig.sync()
        #expect(!rig.speech.isListening)
        #expect(rig.vm.packStartLivingState(on: .orderReady) == .idle)
    }

    @Test("Voice off, or a permission missing: no listening and no prompt", arguments: [
        (false, MicrophonePermissionStatus.granted, VoiceCommandAvailability.ready),
        (true, .undetermined, .ready),
        (true, .denied, .ready),
        (true, .granted, .permissionNeeded),
    ])
    func homesConditionsHold(voiceOn: Bool, mic: MicrophonePermissionStatus, recognition: VoiceCommandAvailability) async {
        let rig = Rig(voiceOn: voiceOn, mic: mic, recognition: recognition)
        await rig.show("pack-A", on: .myPacks)
        #expect(!rig.speech.isListening)
        #expect(rig.audio.micPermissionRequestCount == 0)
        #expect(rig.speech.enableCommandsCallCount == 0)
        #expect(rig.vm.packStartLivingState(on: .myPacks) == .idle)
    }

    // WHY: the word takes the button's path, so a finished pack still asks first,
    // and answering that question gives the word back.
    @Test("A played-through pack asks before it starts over; the word is off meanwhile")
    func playedThroughAsks() async {
        await withMainSerialExecutor {
            let rig = Rig()
            rig.store.markPackQuestionPlayed("q1", packId: "pack-A")
            let vm = rig.vm
            vm.homeVoiceScreen.packScreen = .myPacks
            vm.setPackVoiceTarget(PackVoiceTarget(packId: "pack-A") {
                vm.beginQuizStart(pack: PackPlay(packId: "pack-A", questionCount: 1))
            }, on: .myPacks)
            await rig.sync()

            await rig.say("start")
            await pumpUntil({ vm.packRestartOffer != nil }, "the start-over question was skipped by voice")
            #expect(rig.network.createSessionCallCount == 0)
            #expect(vm.armedPackStart == nil)

            vm.dismissPackRestartOffer()
            await rig.settle()
            #expect(vm.armedPackStart?.target.packId == "pack-A")
        }
    }
}

@Suite("#117 Which pack My packs offers to the word")
@MainActor
struct MyPacksVoiceTargetTests {
    private func only(_ orders: [OrderSnapshot]) async -> String? {
        let model = MyPacksViewModel(service: MockPackOrderService(listResult: .success(orders)))
        await model.refresh()
        return model.onlyPlayablePack?.packId
    }

    @Test("one Start quiz button: that pack; other orders in the list do not matter")
    func onePlayable() async {
        #expect(await only([.mockPending, .mockDelivered, .mockFailed]) == OrderSnapshot.mockDelivered.packId)
        #expect(await only([.mockGenerating]) == OrderSnapshot.mockGenerating.packId, "a growing pack has the button too")
    }

    @Test("several Start quiz buttons, or none: no pack to guess")
    func severalOrNone() async {
        #expect(await only([.mockDelivered, .mockGenerating]) == nil)
        #expect(await only([.mockPending, .mockFailed]) == nil)
    }
}

/// The real screens on a real window: they must report their button themselves.
@Suite("#117 Pack screens report their button", .serialized)
@MainActor
struct PackScreensReportTests {
    private func present(_ view: some View, _ check: () async throws -> Void) async throws {
        let scene = try #require(UIApplication.shared.connectedScenes.first as? UIWindowScene)
        let window = UIWindow(windowScene: scene)
        window.rootViewController = UIHostingController(rootView: view)
        window.isHidden = false
        defer { window.isHidden = true }
        try await check()
    }

    private func reports(_ rig: Rig, _ screen: PackVoiceScreen, _ packId: String?) async -> Bool {
        for _ in 0 ..< 200 {
            if rig.vm.packVoiceTargets[screen]?.packId == packId { return true }
            try? await Task.sleep(for: .milliseconds(10))
        }
        return false
    }

    @Test("The finished order offers its pack; the word closes the sheet and plays it")
    func orderReady() async throws {
        let rig = Rig()
        var played: [String] = []
        let step = OrderPackReadyStep(
            packId: "pack-A", targetCount: 30, voice: PackStartVoice(viewModel: rig.vm, screen: .orderReady),
            onPlayPack: { played.append($0) }, onClose: {}
        )
        try await present(ScrollView { step }) {
            #expect(await reports(rig, .orderReady, "pack-A"))
            rig.vm.homeVoiceScreen.packScreen = .orderReady
            rig.vm.startByVoice()
            #expect(played == ["pack-A"], "the word must run the button's own action")
        }
    }

    @Test("My packs offers its only pack and takes it back when a second one is ready")
    func myPacks() async throws {
        let rig = Rig()
        let second = OrderSnapshot.mockGenerating
        let model = MyPacksViewModel(
            service: MockPackOrderService(listResults: [
                .success([.mockDelivered, .mockPending]), .success([.mockDelivered, second]),
            ]),
            clock: AnyClock(TestClock())
        )
        try await present(NavigationStack { MyPacksView(viewModel: model, onPlayPack: { _ in }, voiceStart: rig.vm) }) {
            #expect(await reports(rig, .myPacks, OrderSnapshot.mockDelivered.packId))
            await model.refresh()
            #expect(await reports(rig, .myPacks, nil))
        }
    }

    @Test("The retry alert over My packs takes the offer back")
    func alertCovers() async throws {
        let rig = Rig()
        let model = MyPacksViewModel(
            service: MockPackOrderService(listResult: .success([.mockDelivered, .mockFailed])), clock: AnyClock(TestClock())
        )
        try await present(NavigationStack { MyPacksView(viewModel: model, onPlayPack: { _ in }, voiceStart: rig.vm) }) {
            #expect(await reports(rig, .myPacks, OrderSnapshot.mockDelivered.packId))
            model.retryErrorMessage = "Session expired"
            #expect(await reports(rig, .myPacks, nil))
        }
    }
}
