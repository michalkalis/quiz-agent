//
//  QuizViewModel+PlayStyle.swift
//  Hangs
//
//  #253 — how the player plays (founder 2026-11-29/30): who plays, the pace
//  and the sound, set by the start setup before Home and changed later on
//  Home (#257.3: the Voice and Timed tiles, the With kids switch).
//

import Foundation

extension QuizViewModel {
    /// The answers of the setup's "Who's playing?": kids while the family
    /// topics are listed, together while the Together tab is on.
    func startSetupWhoOptions(multiplayerEnabled: Bool) -> [StartSetupFlow.Who] {
        var options: [StartSetupFlow.Who] = [.thisPhone]
        if isFamilyModeAvailable { options.append(.kids) }
        if multiplayerEnabled { options.append(.multiplayer) }
        return options
    }

    /// What a returning player's setup opens with (founder 2026-12-02): how
    /// the app plays now. Multiplayer only when it was the last answer and
    /// is still offered; the settings cannot hold it.
    func startSetupPreselection(lastWho: StartSetupFlow.Who?, options: [StartSetupFlow.Who]) -> StartSetupFlow.Picks {
        let who: StartSetupFlow.Who = if lastWho == .multiplayer, options.contains(.multiplayer) {
            .multiplayer
        } else if isFamilyModeOn, options.contains(.kids) {
            .kids
        } else {
            .thisPhone
        }
        return StartSetupFlow.picks(
            who: who,
            pace: settings.quickGame ? .fast : .explained,
            sound: settings.silentMode ? .quiet : .voice,
            band: familySettings.band
        )
    }

    /// The finished setup's picks become the Home settings. Together leaves
    /// them as they are: the host sets the game's rules in the lobby.
    func applyStartSetup(_ picks: StartSetupFlow.Picks) {
        guard picks.who != .multiplayer else { return }
        if let pace = picks.pace { settings.quickGame = pace == .fast }
        if let sound = picks.sound { settings.silentMode = sound == .quiet }
        // The setup asked the kids' age: the same storage as Home's Vek.
        if let band = picks.band { selectFamilyBand(band) }
        setFamilyMode(picks.who == .kids)
        refreshCommandWindow()
    }

    /// The Home "All quiz settings" disclosure was opened (#257.3 replaced
    /// the "How you play" card; the event keeps its name).
    func playSettingsOpened() {
        trackAnalytics(.homePlaySettingsOpened)
    }
}
