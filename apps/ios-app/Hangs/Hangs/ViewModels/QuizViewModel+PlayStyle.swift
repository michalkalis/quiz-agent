//
//  QuizViewModel+PlayStyle.swift
//  Hangs
//
//  #253 — how the player plays (founder 2026-11-29/30): who plays, the pace
//  and the sound, set by the start setup before Home and changed later in
//  the Home "How you play" card and its sheet, with the same words in both.
//

import Foundation

extension QuizViewModel {
    /// What the Home "How you play" card lists under its title.
    enum PlayStylePart: Equatable {
        case kids
        case pace(StartSetupFlow.Pace)
        case sound(StartSetupFlow.Sound)
        case questions(Int)
    }

    /// "Fast · By voice · 8 questions"; a round with kids is set by its topic,
    /// so it names who plays and the sound only.
    var playStyleSummary: [PlayStylePart] {
        let sound = PlayStylePart.sound(settings.silentMode ? .quiet : .voice)
        if isFamilyModeOn { return [.kids, sound] }
        return [.pace(settings.quickGame ? .fast : .explained), sound, .questions(settings.numberOfQuestions)]
    }

    /// The answers of the setup's "Who's playing?": kids while the family
    /// topics are listed, together while the Together tab is on.
    func startSetupWhoOptions(multiplayerEnabled: Bool) -> [StartSetupFlow.Who] {
        var options: [StartSetupFlow.Who] = [.thisPhone]
        if isFamilyModeAvailable { options.append(.kids) }
        if multiplayerEnabled { options.append(.multiplayer) }
        return options
    }

    /// The finished setup's picks become the Home settings. Together leaves
    /// them as they are: the host sets the game's rules in the lobby.
    func applyStartSetup(_ picks: StartSetupFlow.Picks) {
        guard picks.who != .multiplayer else { return }
        if let pace = picks.pace { settings.quickGame = pace == .fast }
        if let sound = picks.sound { settings.silentMode = sound == .quiet }
        // The first time with kids asks for the age on Home.
        setFamilyMode(picks.who == .kids)
        refreshCommandWindow()
    }

    /// The Home "How you play" card opened its sheet.
    func playSettingsOpened() {
        trackAnalytics(.homePlaySettingsOpened)
    }

    /// "With kids" in the sheet for the first time needs the age sheet, which
    /// can only come up once the "How you play" sheet has closed.
    func needsFamilyBand(toPlayWithKids withKids: Bool) -> Bool {
        withKids && familySettings.band == nil
    }
}
