//
//  RoomKidsViewTests.swift
//  HangsTests
//
//  #257.9: the screens of a kids game together. Why it matters: ordinary
//  players must see exactly the picker they had (one extra row only where kids
//  topics exist), and a kids game must end without any ranking device (winner,
//  ranks, awards, share picture) while still showing each child what they knew.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Game together: kids screens (#257.9)")
@MainActor
struct RoomKidsViewTests {
    private let dinosaurs = FamilyTopic(key: "family-dinosaurs", name: "Dinosaury", roundSize: 6)

    private func makeRoom(catalog: [FamilyBand: [FamilyTopic]]) -> RoomViewModel {
        RoomViewModel(
            rooms: MockRoomService(), network: MockNetworkService(), audio: MockAudioService(), solo: .default, deviceId: "d",
            clock: AnyClock(TestClock()), packsEnabled: { true }, kidsCatalog: { catalog }
        )
    }

    private func sheet(catalog: [FamilyBand: [FamilyTopic]], kidsOpen: Bool = false) -> RoomContentSheet {
        let packs = MyPacksViewModel(service: MockPackOrderService(listResult: .success([])), playedCount: { _ in 0 })
        return RoomContentSheet(viewModel: makeRoom(catalog: catalog), packs: packs, kidsOpen: kidsOpen)
    }

    @Test("the picker has the kids row only when kids topics exist")
    func rowOnlyWithTopics() throws {
        let with = try sheet(catalog: FamilyModeFixtures.topics.topicsByBand).inspect()
        _ = try with.find(viewWithAccessibilityIdentifier: "room.content.kids")
        _ = try with.find(text: "Topics for kids")

        let without = try sheet(catalog: [:]).inspect()
        #expect(throws: (any Error).self) { try without.find(viewWithAccessibilityIdentifier: "room.content.kids") }
    }

    @Test("the kids screen offers the ages and the topics of the first age, with the note")
    func kidsScreen() throws {
        let catalog = FamilyModeFixtures.topics.topicsByBand
        let model = makeRoom(catalog: catalog)
        let view = RoomKidsPicker(viewModel: model, picked: .constant(.categories))
        let tree = try view.inspect()
        for band in model.kidsBands {
            _ = try tree.find(viewWithAccessibilityIdentifier: "room.kids.band.\(band.rawValue)")
        }
        for topic in catalog[model.kidsBands[0]] ?? [] {
            _ = try tree.find(viewWithAccessibilityIdentifier: "room.kids.topic.\(topic.key)")
        }
        _ = try tree.find(text: "A kids topic is played on its own, with more time to answer and no ranking at the end.")
    }

    @Test("the guest rules card names topic and age and says there is no ranking")
    func guestCard() throws {
        let card = RoomGuestRulesCard(revealMode: .question, thinkingSeconds: 45, readsAloud: nil, kidsTopic: "Dinosaury", ageBand: .kids4to6, isRanked: false)
        let texts = try card.inspect().findAll(ViewType.Text.self).compactMap { try? $0.string() }
        #expect(texts.contains("Dinosaury · 4–6 · no ranking"))

        let ordinary = RoomGuestRulesCard(revealMode: .question, thinkingSeconds: 15, readsAloud: nil)
        let plain = try ordinary.inspect().findAll(ViewType.Text.self).compactMap { try? $0.string() }
        #expect(!plain.contains { $0.contains("no ranking") })
    }

    private func kidsFinal() async -> RoomViewModel {
        let rooms = MockRoomService()
        rooms.kidsGame = ("kids_4_6", RoomState.Topic(key: "family-dinosaurs", name: "Dinosaury"))
        let network = MockNetworkService()
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        network.onStartQuiz = { [rooms] in rooms.beginGame() }
        let store = MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-kids-final-\(UUID().uuidString)")!)
        let model = RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "d", accountName: "Michal",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-kids-final-n-\(UUID().uuidString)")!),
            settingsStore: store, clock: AnyClock(TestClock()), languageCode: "en", isOffCellular: { true }
        )
        await model.beginHosting()
        await model.startGame()
        await model.readTask?.value
        await model.submitOption(key: "b")
        await model.next()
        await model.readTask?.value
        model.typedAnswer = "Canberra"
        await model.submitTypedAnswer()
        await model.next()
        model.stopAll()
        return model
    }

    @Test("a kids game ends with no winner, ranks, awards or share, and players in join order with counts")
    func unrankedFinal() async throws {
        let model = await kidsFinal()
        #expect(model.screen == .finished)
        #expect(!model.isRanked)
        let tree = try RoomFinalView(viewModel: model, onShowPlans: {}, onClose: {}).inspect()
        func has(_ id: String) -> Bool { (try? tree.find(viewWithAccessibilityIdentifier: id)) != nil }

        #expect(has("room.final.kids"))
        #expect(!has("room.final.winner"))
        #expect(!has("room.final.share"))
        #expect(!has("room.final.rank.1"))
        #expect(!has("room.final.award.fastest"))
        #expect(has("room.final.kids.player.\(MockRoomService.youId)"))
        #expect(has("room.done"))
        #expect(has("room.playAgain"), "the host can play again")
        #expect(model.rankRows.map(\.id) == model.players.map(\.participantId), "join order, not by score")
        let texts = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
        #expect(texts.contains("Finished"))
        #expect(texts.contains("Dinosaury"))
        #expect(texts.contains("4–6"))
    }

    @Test("an ordinary game still ends with the winner, ranks and share")
    func rankedFinalUnchanged() async throws {
        let rooms = MockRoomService()
        let network = MockNetworkService()
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        network.onStartQuiz = { [rooms] in rooms.beginGame() }
        let model = RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "d", accountName: "Michal",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-kids-ranked-n-\(UUID().uuidString)")!),
            settingsStore: MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-kids-ranked-\(UUID().uuidString)")!),
            clock: AnyClock(TestClock()), languageCode: "en", isOffCellular: { true }
        )
        await model.beginHosting()
        await model.startGame()
        await model.readTask?.value
        await model.submitOption(key: "b")
        await model.next()
        await model.readTask?.value
        model.typedAnswer = "Canberra"
        await model.submitTypedAnswer()
        await model.next()
        model.stopAll()

        let tree = try RoomFinalView(viewModel: model, onShowPlans: {}, onClose: {}).inspect()
        _ = try tree.find(viewWithAccessibilityIdentifier: "room.final.winner")
        _ = try tree.find(viewWithAccessibilityIdentifier: "room.final.share")
        #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "room.final.kids") }
    }
}
