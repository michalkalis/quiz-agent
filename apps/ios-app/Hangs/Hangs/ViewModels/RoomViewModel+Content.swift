//
//  RoomViewModel+Content.swift
//  Hangs
//
//  #232 (founder 2026-11-14, variant 5A): "What we play" in the host's lobby.
//  A room's session is fixed once made, so other content means a new session.
//  #240.9: the room moves onto it with everyone in it, so a link the host
//  already sent keeps working and guests who joined stay in the game.
//

import Foundation
import os

extension RoomViewModel {
    /// The host can still pick what the room plays. #249.1: the categories are
    /// always on offer; only the packs depend on `packsEnabled`.
    var canChangeContent: Bool {
        isHost && state?.status == .lobby
    }

    /// The room's categories, minus an extra the server no longer lists, so a
    /// rotated-out or switched-off extra never reaches the new session.
    var offeredCategories: [String] {
        let listed = Set(extraCategories().map(\.key))
        return settings.categories.filter { !ExtraCategory.isExtra($0) || listed.contains($0) }
    }

    /// "All Categories", the one category's name, or a count: the lobby row's summary.
    var categorySummary: String {
        var shown = solo
        shown.categories = offeredCategories
        return shown.categoryDisplayName(extras: extraCategories())
    }

    /// Moves the lobby to a session with `newContent` (and, for categories,
    /// the host's `categories`); on failure the room and the choice stay.
    /// The room's categories are kept apart from solo's (#212, #249.1).
    func play(_ newContent: RoomContent, categories newCategories: [String]? = nil) async {
        let target = newContent == .categories ? (newCategories ?? settings.categories) : settings.categories
        let changesCategories = newContent == .categories && target != settings.categories
        guard newContent != content || changesCategories, canChangeContent, let old = created, let name = hostName else { return }
        let previous = content
        let previousSettings = settings
        let previousChoices = settingsStore.loadChoices()
        content = newContent
        if changesCategories {
            settings.categories = target
            var choices = previousChoices
            choices.pick(.categories, from: settings)
            settingsStore.save(choices)
        }
        isWorking = true
        defer { isWorking = false }
        do {
            let room = try await createRoom(hostName: name, moving: old.roomId)
            guard !hasLeft else {
                // Closed while it was on its way: nobody waits in a lobby without a host.
                try? await network.endSession(sessionId: room.sessionId)
                return
            }
            moveToRoom(room)
            // The room left the old session; nothing plays it any more.
            try? await network.endSession(sessionId: old.sessionId)
            if changesCategories {
                analytics.track(.roomSettingsChanged(setting: .categories, value: target.isEmpty ? "all" : target.joined(separator: ","), surface: .lobby))
            }
            await refresh()
            startPolling()
        } catch {
            guard !hasLeft else { return }
            Logger.network.error("Room content change failed: \(error, privacy: .public)")
            content = previous
            settings = previousSettings
            settingsStore.save(previousChoices)
            errorMessage = Self.contentMessage(for: error)
        }
    }

    /// #256.6b: what the server says when the room cannot play a pack (yet);
    /// anything else is the generic failure.
    static func contentMessage(for error: Error) -> String {
        guard case let NetworkError.serverError(_, detail) = error else { return genericMessage }
        switch detail {
        case "Only a finished pack can be played together":
            return String(localized: "Only a finished pack can be played together. Pick it again once all its questions are ready.", bundle: .interface, locale: .interface, comment: "Hra spolu: the server refused a custom pack that is not finished (feature off or the host's app too old)")
        case "The pack's first questions are not ready yet":
            return String(localized: "The pack's first questions aren't ready yet. Try again in a moment.", bundle: .interface, locale: .interface, comment: "Hra spolu: the custom pack being made has no stored question yet")
        case "Everyone needs the latest app to play a pack that is still being made":
            return oldBuildMessage
        default:
            return genericMessage
        }
    }

    /// #256.6b: someone in the room (or the player joining) has an older Trubbo.
    static var oldBuildMessage: String {
        String(localized: "Everyone needs the latest version of Trubbo to play a pack that is still being made.", bundle: .interface, locale: .interface, comment: "Hra spolu: a player's app is too old for a custom pack still being made; everyone must update")
    }
}
