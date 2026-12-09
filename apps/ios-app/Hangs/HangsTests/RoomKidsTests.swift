//
//  RoomKidsTests.swift
//  HangsTests
//
//  #257.9 (founder 2026-12-09): a kids topic in a game together. Why it matters:
//  a kids game must reach the server as one kids topic of one age (else the
//  room plays grown-up questions), give small players more time without
//  changing the host's own time for the next adult game, end without a ranking
//  (nobody under 12 should "lose"), and never bother ordinary players.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Game together: kids topics (#257.9)")
@MainActor
struct RoomKidsTests {
    private let rooms = MockRoomService()
    private let network = MockNetworkService()
    private let clock = TestClock<Duration>()
    private let defaults = UserDefaults(suiteName: "room-kids-\(UUID().uuidString)")!
    private let dinosaurs = FamilyTopic(key: "family-dinosaurs", name: "Dinosaury", roundSize: 6)
    private let lego = FamilyTopic(key: "family-lego", name: "LEGO", roundSize: 10)

    private func makeModel(catalog: [FamilyBand: [FamilyTopic]]? = nil, homeKids: RoomContent? = nil, thinking: Int? = 15) -> RoomViewModel {
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        rooms.conditions.networkClock = AnyClock(clock)
        let store = MultiplayerSettingsStore(defaults: defaults)
        if let thinking { store.save(MultiplayerSettings(thinkingSeconds: thinking)) }
        return RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "device",
            accountName: "Michal",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-kids-names-\(UUID().uuidString)")!),
            settingsStore: store, clock: AnyClock(clock), languageCode: "sk",
            isOffCellular: { true }, packsEnabled: { true },
            kidsCatalog: { catalog ?? FamilyModeFixtures.topics.topicsByBand }, homeKids: { homeKids },
            pendingLeaves: PendingRoomLeaveStore(defaults: UserDefaults(suiteName: "room-kids-leave-\(UUID().uuidString)")!)
        )
    }

    @Test("no kids row without topics; with them every band that has one is offered")
    func availability() {
        #expect(makeModel(catalog: [:]).kidsBands.isEmpty, "family mode off or no content: ordinary players see nothing new")
        #expect(makeModel(catalog: [.kids7to9: []]).kidsBands.isEmpty)
        #expect(makeModel().kidsBands == FamilyBand.allCases.filter { !(FamilyModeFixtures.topics.topicsByBand[$0] ?? []).isEmpty })
    }

    @Test("a kids topic reaches the session as one topic of one age, with the topic's round size")
    func createSendsBandAndTopic() async {
        let model = makeModel()
        await model.beginHosting()
        defer { model.stopAll() }

        await model.play(.kids(band: .kids4to6, topic: dinosaurs))

        #expect(network.capturedAgeBand == "kids_4_6")
        #expect(network.capturedCategories == ["family-dinosaurs"])
        #expect(network.capturedMaxQuestions == 6)
        #expect(model.content == .kids(band: .kids4to6, topic: dinosaurs))
    }

    @Test("playing again after a kids game asks for the same band and topic")
    func playAgainKeepsKids() async {
        let model = makeModel()
        await model.beginHosting()
        defer { model.stopAll() }
        await model.play(.kids(band: .kids7to9, topic: lego))
        network.capturedAgeBand = nil
        network.capturedCategories = nil

        _ = try? await model.createRoom(hostName: "Michal", moving: "r_mock")

        #expect(network.capturedAgeBand == "kids_7_9")
        #expect(network.capturedCategories == ["family-lego"])
    }

    @Test("an ordinary game sends no age band")
    func ordinaryHasNoBand() async {
        let model = makeModel()
        await model.beginHosting()
        defer { model.stopAll() }
        #expect(network.capturedAgeBand == nil)
    }

    @Test("the answer time is 45 s for 4–6 and 30 s for older kids, and the host's time comes back")
    func timeFollowsBandAndRestores() async {
        let model = makeModel(thinking: 20)
        await model.beginHosting()
        defer { model.stopAll() }

        await model.play(.kids(band: .kids4to6, topic: dinosaurs))
        #expect(model.settings.thinkingSeconds == 45)
        await model.play(.kids(band: .kids7to9, topic: lego))
        #expect(model.settings.thinkingSeconds == 30)
        await model.play(.categories, categories: ["sports"])

        #expect(model.settings.thinkingSeconds == 20, "the host's own time is not lost to a kids game")
        #expect(MultiplayerSettingsStore(defaults: defaults).load().thinkingSeconds == 20)
    }

    @Test("a time the host picks during a kids game is not kept as their own")
    func hostTimeInKidsIsNotStored() async {
        let model = makeModel(thinking: 15)
        await model.beginHosting()
        defer { model.stopAll() }
        await model.play(.kids(band: .kids4to6, topic: dinosaurs))

        await model.setThinkingSeconds(60)
        #expect(model.settings.thinkingSeconds == 60, "the host can still change it")
        await model.play(.categories)

        #expect(model.settings.thinkingSeconds == 15)
        #expect(MultiplayerSettingsStore(defaults: defaults).loadChoices().thinkingSeconds == 15, "the host's saved time, not the kids game's 60")
    }

    @Test("a host who never picked a time does not get one saved by a kids game")
    func noPickStaysNoPick() async {
        let model = makeModel(thinking: nil)
        await model.beginHosting()
        defer { model.stopAll() }

        await model.play(.kids(band: .kids4to6, topic: dinosaurs))
        await model.setThinkingSeconds(60)
        await model.play(.categories)

        #expect(model.settings.thinkingSeconds == MultiplayerSettings().thinkingSeconds)
        #expect(MultiplayerSettingsStore(defaults: defaults).loadChoices().thinkingSeconds == nil)
    }

    @Test("Home with kids on pre-fills the game with its band and topic")
    func homePrefill() async {
        let model = makeModel(homeKids: .kids(band: .kids7to9, topic: lego), thinking: 15)
        await model.beginHosting()
        defer { model.stopAll() }

        #expect(model.content == .kids(band: .kids7to9, topic: lego))
        #expect(model.settings.thinkingSeconds == 30)
        #expect(network.capturedAgeBand == "kids_7_9")
        #expect(network.capturedCategories == ["family-lego"])
    }

    @Test("without kids on at Home the game is ordinary")
    func homeWithoutKids() async {
        let model = makeModel(homeKids: nil)
        #expect(model.content == .categories)
        #expect(model.settings.thinkingSeconds == 15)
    }

    // WHY: a slow create must show progress, and a failed one must put the
    // host back where they were (content, time) with a message, never stuck.
    @Test("a slow kids change shows progress; a failed one restores content and time")
    func slowThenFailedChange() async {
        let model = makeModel(thinking: 20)
        await model.beginHosting()
        defer { model.stopAll() }
        let hold = rooms.conditions.hold(.createRoom)
        let change = Task { await model.play(.kids(band: .kids4to6, topic: dinosaurs)) }
        await pumpUntil { hold.heldCount == 1 }
        #expect(model.isWorking, "the host sees progress while the call is out")

        rooms.conditions.setNetworkCondition(.serverError(statusCode: 500), for: [.createRoom])
        hold.release()
        await advanceUntil(clock, limit: .seconds(60)) { model.errorMessage != nil }
        await change.value

        #expect(model.content == .categories)
        #expect(model.settings.thinkingSeconds == 20)
        #expect(model.timeBeforeKids == nil)
        #expect(!model.isWorking)
        await model.leave()
        #expect(model.hasLeft, "the host can always leave after a failed change")
    }

    @Test("decoding: the kids fields are read, and a state without them is a ranked game")
    func decoding() throws {
        let kids = """
        {"room_id":"r","version":2,"changed":true,"status":"finished","age_band":"kids_4_6",
         "topic":{"key":"family-dinosaurs","name":"Dinosaury"},"ranked":false,
         "ranking":[{"participant_id":"a","rank":0,"score":0,"correct_count":3}]}
        """
        let state = try JSONDecoder().decode(RoomState.self, from: Data(kids.utf8))
        #expect(state.ageBand == "kids_4_6")
        #expect(state.topic == RoomState.Topic(key: "family-dinosaurs", name: "Dinosaury"))
        #expect(!state.isRanked)

        let old = #"{"room_id":"r","version":1,"changed":true,"status":"lobby"}"#
        let plain = try JSONDecoder().decode(RoomState.self, from: Data(old.utf8))
        #expect(plain.ranked == nil)
        #expect(plain.isRanked, "an older server never says ranked: false, so the game is ranked")
        #expect(plain.topic == nil)
    }

    @Test("the lobby line and the rules summary part are the agreed words")
    func lines() {
        #expect(RoomViewModel.kidsLine(topic: "Dinosaury", band: .kids4to6) == "Dinosaury · 4–6")
        #expect(RoomViewModel.noRankingText == "no ranking")
    }
}
