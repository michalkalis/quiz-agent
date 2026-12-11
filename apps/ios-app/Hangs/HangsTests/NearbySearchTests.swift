//
//  NearbySearchTests.swift
//  HangsTests
//
//  The search for games nearby. Why these matter: the server allows 30
//  requests a minute for it, and a phone that asked every 3 s while the server
//  said "too many" kept being refused for the whole session (TestFlight 1.4
//  build 97). The search must stay under the limit, rest whenever Home is not
//  on screen, back off after any failure and never stack a second call on a
//  slow one. Time runs on an injected clock.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Search for games nearby: calm polling")
@MainActor
struct NearbySearchTests {
    private let rooms = MockRoomService()
    private let clock = TestClock<Duration>()

    private func makeRoom() -> RoomViewModel {
        RoomViewModel(
            rooms: rooms, network: MockNetworkService(), audio: MockAudioService(), solo: .default,
            deviceId: "device", clock: AnyClock(clock), isOffCellular: { true }
        )
    }

    private func settle() async {
        for _ in 0 ..< 30 { await Task.yield() }
    }

    private func advance(_ seconds: Int) async {
        await settle()
        await clock.advance(by: .seconds(seconds))
        await settle()
    }

    @Test("asks every 6 seconds, well under the server's 30 a minute")
    func interval() async {
        let room = makeRoom()
        room.startNearbySearch()
        await settle()
        #expect(rooms.nearbyCalls == 1)
        await advance(5)
        #expect(rooms.nearbyCalls == 1)
        await advance(1)
        #expect(rooms.nearbyCalls == 2)
        room.stopNearbySearch()
    }

    @Test("a stopped search stays quiet however long Home is away")
    func stops() async {
        let room = makeRoom()
        room.startNearbySearch()
        await settle()
        room.stopNearbySearch()
        await advance(120)
        #expect(rooms.nearbyCalls == 1)
    }

    @Test("Home leaving the screen or the app going inactive ends the search")
    func homeNotShowing() async {
        let entry = TogetherEntry(makeRoom: makeRoom)
        entry.syncSearch(offered: true, homeShowing: true)
        await settle()
        entry.syncSearch(offered: true, homeShowing: false)
        await advance(120)
        #expect(rooms.nearbyCalls == 1)
        entry.syncSearch(offered: true, homeShowing: true)
        await settle()
        #expect(rooms.nearbyCalls == 2)
        entry.syncSearch(offered: true, homeShowing: false)
    }

    @Test("repeated sync while Home stays up does not fire an extra search")
    func syncIsQuiet() async {
        let entry = TogetherEntry(makeRoom: makeRoom)
        for _ in 0 ..< 3 { entry.syncSearch(offered: true, homeShowing: true) }
        await settle()
        #expect(rooms.nearbyCalls == 1)
        entry.syncSearch(offered: true, homeShowing: false)
    }

    @Test("a refused search doubles the wait up to a minute; one success resets it")
    func backoff() async {
        rooms.conditions.setNetworkCondition(.serverError(statusCode: 429), for: [.nearbyRooms])
        let room = makeRoom()
        room.startNearbySearch()
        await settle()
        #expect(rooms.nearbyCalls == 1)
        var expected = 1
        for wait in [12, 24, 48, 60, 60] {
            await advance(wait - 1)
            #expect(rooms.nearbyCalls == expected, "still waiting \(wait) s")
            await advance(1)
            expected += 1
            #expect(rooms.nearbyCalls == expected)
        }
        rooms.conditions.setNetworkCondition(nil, for: [.nearbyRooms])
        await advance(60)
        #expect(room.nearbyStatus == .found)
        let afterSuccess = rooms.nearbyCalls
        await advance(6)
        #expect(rooms.nearbyCalls == afterSuccess + 1, "back to the 6 s rhythm")
        room.stopNearbySearch()
    }

    @Test("a refused search shows the player nothing: the list stays as it was")
    func listStays() async {
        rooms.nearby = [NearbyRoom(roomId: "r", hostName: "Host", hostColor: nil, playerCount: 1)]
        let room = makeRoom()
        await room.searchNearby()
        rooms.conditions.setNetworkCondition(.serverError(statusCode: 429), for: [.nearbyRooms])
        await room.searchNearby()
        #expect(room.nearby.count == 1)
        #expect(room.nearbyStatus == .found)
        #expect(room.errorMessage == nil)
    }

    @Test("a slow search is not joined by a second one")
    func noStacking() async {
        let hold = rooms.conditions.hold(.nearbyRooms)
        let room = makeRoom()
        room.startNearbySearch()
        room.startNearbySearch()
        await settle()
        await advance(30)
        #expect(hold.arrivals == 1)
        #expect(rooms.nearbyCalls == 1)
        hold.release()
        room.stopNearbySearch()
    }

    @Test("a search started after a stop is not cleared by the old one ending")
    func restartAfterStop() async {
        let room = makeRoom()
        room.startNearbySearch()
        await settle()
        room.stopNearbySearch()
        room.startNearbySearch()
        await settle()
        #expect(room.nearbyTask != nil)
        let calls = rooms.nearbyCalls
        room.startNearbySearch()
        await settle()
        #expect(rooms.nearbyCalls == calls)
        room.stopNearbySearch()
    }
}
