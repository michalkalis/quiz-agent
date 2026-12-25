//
//  TogetherEntryTests.swift
//  HangsTests
//
//  #257.8 (founder 2026-12-08): a game together opens from Home. Why these
//  matter:
//  - the Together tab is gone, so every way into a game (the button, the
//    nearby notice, a join link, the start setup) must still reach one;
//  - Multiplayer leaves only with the server switch; "With kids" keeps it
//    (#257.9: a kids game together exists now);
//  - the notice never names a host and the sheet never shows an empty
//    "Looking for games…" right after the notice promised one.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#257.8 Multiplayer on Home")
@MainActor
struct TogetherEntryTests {
    private let rooms = MockRoomService()
    private let analytics = MockAnalyticsClient()

    private func makeRoom() -> RoomViewModel {
        RoomViewModel(
            rooms: rooms, network: MockNetworkService(), audio: MockAudioService(), solo: .default,
            deviceId: "device", analytics: analytics, clock: AnyClock(TestClock()), isOffCellular: { true }
        )
    }

    private func makeEntry() -> TogetherEntry {
        TogetherEntry(makeRoom: makeRoom)
    }

    private func nearby(_ count: Int) -> [NearbyRoom] {
        (0 ..< count).map { NearbyRoom(roomId: "r\($0)", hostName: "Host \($0)", hostColor: nil, playerCount: 1) }
    }

    // MARK: Visibility

    @Test("Multiplayer is offered exactly while the server switch is on")
    func offered() {
        #expect(TogetherEntry.isOffered(enabled: true))
        #expect(!TogetherEntry.isOffered(enabled: false))
    }

    @Test("the notice says one game or several, and nothing for none")
    func noticeLine() {
        #expect(HomeNearbyNotice.line(nearbyCount: 0) == nil)
        #expect(HomeNearbyNotice.line(nearbyCount: 1) == "A game is nearby")
        #expect(HomeNearbyNotice.line(nearbyCount: 2) == "More games are nearby")
        #expect(HomeNearbyNotice.line(nearbyCount: 5) == "More games are nearby")
    }

    @Test("the notice keeps no snapshot once no game is nearby, so a later game shows it again")
    func noticeComesBack() {
        #expect(HomeNearbyNotice.retainedCount(1) == 1)
        #expect(HomeNearbyNotice.retainedCount(0) == nil)
        #expect(HomeNearbyNotice.line(nearbyCount: HomeNearbyNotice.retainedCount(0) ?? 1) == "A game is nearby")
    }

    private func homeIDs(together: TogetherEntry?, kids: Bool = false, nearbyRooms: Int = 0) async throws -> (ids: Set<String>, texts: [String]) {
        let store = MockPersistenceStore()
        store.familySettings = FamilySettings(isOn: kids, band: kids ? .kids7to9 : nil)
        let vm = QuizViewModel(
            networkService: Fixtures.makeFullMockNetwork { $0.stubbedFamilyTopics = FamilyModeFixtures.topics },
            audioService: MockAudioService(), persistenceStore: store,
            silenceDetectionService: MockSilenceDetectionService(), clock: AnyClock(TestClock()),
            analytics: MockAnalyticsClient()
        )
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        if let together {
            rooms.nearby = nearby(nearbyRooms)
            together.syncSearch(offered: true, homeShowing: false)
            await together.room?.searchNearby()
        }
        let config = AppConfigStore(
            fetch: { RemoteAppConfig(minVersionAppStore: nil, minVersionTestflight: nil, ordersEnabled: true, notice: nil, familyModeEnabled: kids) },
            defaults: UserDefaults(suiteName: "together-home-\(UUID().uuidString)")!,
            sendsTestFlightChannel: true,
            storefront: { nil }
        )
        await config.refresh()
        let view = HomeView(viewModel: vm, appConfig: config, together: together)
        var ids: Set<String> = []
        var texts: [String] = []
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            for id in ["home.multiplayer", "home.nearbyNotice", "home.startQuiz", "home.startFamily"]
                where (try? tree.find(viewWithAccessibilityIdentifier: id)) != nil { ids.insert(id) }
            texts = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
        }
        return (ids, texts)
    }

    @Test("Home shows Multiplayer beside Start")
    func buttonShows() async throws {
        let home = try await homeIDs(together: makeEntry())
        #expect(home.ids.isSuperset(of: ["home.multiplayer", "home.startQuiz"]))
        #expect(!home.ids.contains("home.nearbyNotice"), "nothing nearby, no notice")
    }

    @Test("Home without the entry (server switch off) has no Multiplayer")
    func switchOff() async throws {
        let home = try await homeIDs(together: nil)
        #expect(!home.ids.contains("home.multiplayer"))
        #expect(home.ids.contains("home.startQuiz"))
    }

    @Test("With kids on, Multiplayer and the notice stay: a kids game together exists (#257.9)")
    func kidsKeepIt() async throws {
        let home = try await homeIDs(together: makeEntry(), kids: true, nearbyRooms: 1)
        #expect(home.ids.contains("home.startFamily"))
        #expect(home.ids.isSuperset(of: ["home.multiplayer", "home.nearbyNotice"]))
    }

    @Test("one game nearby: a notice without any host name")
    func oneGame() async throws {
        let home = try await homeIDs(together: makeEntry(), nearbyRooms: 1)
        #expect(home.ids.contains("home.nearbyNotice"))
        #expect(home.texts.contains("A game is nearby"))
        #expect(!home.texts.contains { $0.contains("Host") })
    }

    @Test("several games nearby: one line, still no host names")
    func manyGames() async throws {
        let home = try await homeIDs(together: makeEntry(), nearbyRooms: 3)
        #expect(home.texts.contains("More games are nearby"))
        #expect(!home.texts.contains { $0.contains("Host") })
    }

    // MARK: The sheet and the hand-over to the game

    @Test("opening the sheet counts the visit, whatever opened it")
    func openCounts() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: false)
        entry.openSheet(source: .button)
        #expect(entry.isSheetUp)
        #expect(analytics.events == [.togetherOpened])
    }

    @Test("the sheet's room starts with the games the notice already found")
    func sheetKeepsFoundGames() async {
        rooms.nearby = nearby(1)
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: false)
        await entry.room?.searchNearby()
        entry.openSheet(source: .nearbyNotice)
        #expect(entry.room?.nearby.count == 1, "the list must not flash 'Looking for games…'")
    }

    @Test("each visit gets a fresh room, so a game takes the settings of that moment")
    func freshRoomEachVisit() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: false)
        let first = entry.room?.id
        entry.openSheet(source: .button)
        #expect(entry.room?.id != first)
    }

    // WHY: presenting the full-screen game over a sheet that is still closing
    // drops the game; it must wait for the sheet to be gone.
    @Test("a game opened from the sheet waits for the sheet to close")
    func gameWaitsForSheet() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: false)
        entry.openSheet(source: .button)
        let game = entry.room!
        #expect(entry.gameOpened(game) == nil)
        #expect(!entry.isSheetUp)
        #expect(entry.sheetDismissed()?.id == game.id)
        #expect(entry.sheetDismissed() == nil, "handed over once")
    }

    // WHY: a join link or a QR code used to land on the Together tab; with no
    // sheet up the game opens at once.
    @Test("a join link with no sheet up opens its game at once")
    func linkOpensGameAtOnce() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: true)
        let game = makeRoom()
        #expect(entry.gameOpened(game)?.id == game.id)
        #expect(entry.room == nil, "Home makes a fresh room after the game")
    }

    @Test("a join link over the open sheet closes the sheet first")
    func linkOverSheet() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: false)
        entry.openSheet(source: .nearbyNotice)
        let game = makeRoom()
        #expect(entry.gameOpened(game) == nil)
        #expect(entry.sheetDismissed()?.id == game.id)
    }

    @Test("switching Multiplayer off drops the room and its search")
    func switchedOff() {
        let entry = makeEntry()
        entry.syncSearch(offered: true, homeShowing: true)
        #expect(entry.room != nil)
        entry.syncSearch(offered: false, homeShowing: true)
        #expect(entry.room == nil)
    }
}
