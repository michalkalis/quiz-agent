//
//  QuizViewModel+PlayStyle.swift
//  Hangs
//
//  #253 — how the player plays (founder 2026-11-29/30): who plays, the pace
//  and the sound, set by the start setup before Home and changed later in
//  the Home "How you play" card and its sheet, with the same words in both.
//  Since 2026-12-01 the sheet also holds the language and the difficulty.
//

import Foundation

extension QuizViewModel {
    /// What the Home "How you play" card lists under its title.
    enum PlayStylePart: Equatable {
        case kids
        case pace(StartSetupFlow.Pace)
        case sound(StartSetupFlow.Sound)
        case questions(Int)
        /// The quiz language's own name ("Slovenčina").
        case language(String)
        /// A difficulty id: easy, medium, hard, random.
        case difficulty(String)
    }

    /// The card's first line: "Slovenčina · Random difficulty"; with kids the
    /// age picks the questions, so the language only.
    var playStyleQuizLine: [PlayStylePart] {
        let language = PlayStylePart.language(Language.selectable(settings.language).nativeName)
        if isFamilyModeOn { return [language] }
        return [language, .difficulty(settings.difficulty)]
    }

    /// "Fast · By voice · 8 questions"; a round with kids is set by its topic,
    /// so it names who plays, the pace and the sound.
    var playStyleSummary: [PlayStylePart] {
        let sound = PlayStylePart.sound(settings.silentMode ? .quiet : .voice)
        let pace = PlayStylePart.pace(settings.quickGame ? .fast : .explained)
        if isFamilyModeOn { return [.kids, pace, sound] }
        return [pace, sound, .questions(settings.numberOfQuestions)]
    }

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
