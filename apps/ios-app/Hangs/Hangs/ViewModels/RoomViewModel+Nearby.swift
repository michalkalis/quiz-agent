//
//  RoomViewModel+Nearby.swift
//  Hangs
//
//  The search for games on this Wi-Fi (Home's notice and the Multiplayer start
//  screen). The server allows 30 requests a minute for it, so it asks every
//  6 s; any failure (429 included) doubles the wait up to a minute, a success
//  resets it. Nothing is shown to the player: the list simply stays as it is.
//

import Foundation

extension RoomViewModel {
    static let nearbyInterval: Duration = .seconds(6)
    static let nearbyMaxInterval: Duration = .seconds(60)

    /// Keeps the "games on this Wi-Fi" list fresh while the start screen is up.
    /// One search at a time: asking again while it runs changes nothing.
    func startNearbySearch() {
        guard nearbyTask == nil else { return }
        nearbyGeneration += 1
        let generation = nearbyGeneration
        nearbyTask = Task { [weak self] in
            var wait = Self.nearbyInterval
            while let self, !Task.isCancelled, self.screen == .start {
                let succeeded = await self.searchNearby()
                wait = succeeded ? Self.nearbyInterval : min(wait * 2, Self.nearbyMaxInterval)
                do { try await self.clock.sleep(for: wait) } catch { break }
            }
            if let self, self.nearbyGeneration == generation { self.nearbyTask = nil }
        }
    }

    func stopNearbySearch() {
        nearbyTask?.cancel()
        nearbyTask = nil
    }

    /// One search. False when the call failed (the caller backs off).
    @discardableResult
    func searchNearby() async -> Bool {
        guard await isOffCellular() else {
            nearbyStatus = .offWiFi
            nearby = []
            return true
        }
        do {
            nearby = try await rooms.nearbyRooms()
            nearbyStatus = .found
            return true
        } catch {
            nearbyStatus = nearby.isEmpty ? .failed : .found
            return false
        }
    }
}
