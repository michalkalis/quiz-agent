//
//  TogetherEntry.swift
//  Hangs
//
//  #257.8 (founder 2026-12-08): a game together opens from Home, not from a
//  tab. Owns the room Home keeps for the "game nearby" notice and the
//  Multiplayer sheet, and the hand-over from the sheet to the full-screen game.
//

import Combine
import SwiftUI

@MainActor
final class TogetherEntry: ObservableObject {
    /// What opened the sheet.
    enum Source { case button, nearbyNotice }

    /// The room that searches for games nearby and, once the sheet opens, hosts or joins.
    @Published private(set) var room: RoomViewModel?
    @Published var isSheetUp = false
    private var pendingGame: RoomViewModel?
    private let makeRoom: () -> RoomViewModel

    init(makeRoom: @escaping () -> RoomViewModel) {
        self.makeRoom = makeRoom
    }

    /// Whether Home offers Multiplayer at all: the server switch (which already
    /// carries the App Store hiding) and not while "With kids" is on (#257.9).
    static func isOffered(enabled: Bool, kidsOn: Bool) -> Bool {
        enabled && !kidsOn
    }

    /// Searches for games nearby on Home only: the search is a server call that
    /// matches by network, it asks the phone for no permission.
    func syncSearch(offered: Bool, homeShowing: Bool) {
        guard offered else {
            room?.stopNearbySearch()
            room = nil
            return
        }
        if room == nil { room = makeRoom() }
        if homeShowing, !isSheetUp {
            room?.startNearbySearch()
        } else if !isSheetUp {
            room?.stopNearbySearch()
        }
    }

    /// The Multiplayer button or the nearby notice. Each visit starts with the
    /// solo settings of that moment.
    func openSheet(source _: Source) {
        let fresh = makeRoom()
        if let room {
            room.stopNearbySearch()
            fresh.inheritNearby(from: room)
        }
        room = fresh
        fresh.tabOpened()
        isSheetUp = true
    }

    /// A game starts (hosted, joined, or a link): it takes the full screen, once
    /// the sheet is gone. Returns the game to show now, nil when it waits for the sheet.
    func gameOpened(_ game: RoomViewModel) -> RoomViewModel? {
        guard isSheetUp else {
            room = nil
            return game
        }
        pendingGame = game
        isSheetUp = false
        return nil
    }

    /// The sheet is gone: the game that waited for it. The room stays through
    /// the closing animation, then a game takes it away and Home makes a fresh one.
    func sheetDismissed() -> RoomViewModel? {
        defer { pendingGame = nil }
        if pendingGame != nil { room = nil }
        return pendingGame
    }
}
