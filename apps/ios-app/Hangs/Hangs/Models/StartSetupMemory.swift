//
//  StartSetupMemory.swift
//  Hangs
//
//  #253 — what the start setup remembers between days (founder 2026-12-02):
//  whether it still comes by itself, how many times in a row it was skipped
//  or finished unchanged, and the last "Who's playing?" answer (the settings
//  cannot hold "Multiplayer").
//

import Foundation

nonisolated struct StartSetupMemory: Codable, Equatable, Sendable {
    /// Off after "Don't show this again", after the same answers twice in a
    /// row, or by the Home "How you play" switch, which also turns it back on.
    var autoShows = true
    var skipsInARow = 0
    /// Finishes in a row that kept every preselected answer.
    var unchangedInARow = 0
    var lastWho: String?
}
