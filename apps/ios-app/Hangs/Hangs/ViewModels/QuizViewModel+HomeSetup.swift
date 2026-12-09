//
//  QuizViewModel+HomeSetup.swift
//  Hangs
//
//  #257.3 (founder 2026-12-08): Home is the game setup screen. The two tiles
//  "Voice" and "Timed" are the settings the old "How you play" sheet held as
//  "Audio mode" and "Game mode"; they write the same settings through the
//  same setters, so the analytics events, the command listener and the quiz
//  read exactly what they read before.
//

import Foundation

extension QuizViewModel {
    /// The countdown choices of the "Time per question" row: the thinking-time
    /// presets without "No limit" (a timed game has a limit).
    static let homeTimeOptions = QuizSettings.thinkingTimeOptions.filter { $0 > 0 }

    /// "Voice" is the other side of silent mode: the quiz speaks and listens.
    var isHomeVoiceOn: Bool { !settings.silentMode }

    /// Turning voice on behaves as turning the audio mode on did.
    func setHomeVoice(_ on: Bool) {
        setSilentMode(!on)
    }

    /// The countdown a timed game runs with: the saved preset, or the default
    /// one while the saved value is "No limit" (-1). A timed game has a
    /// limit, but the saved "No limit" is left alone so it comes back when
    /// Timed goes off. The one place the time row, the tile line and the
    /// game's think window read it.
    var timedThinkingSeconds: Int {
        Self.homeTimeOptions.contains(settings.thinkingTime) ? settings.thinkingTime : QuizSettings.defaultThinkingTime
    }

    /// "Timed" is the quick game. It writes nothing else: a saved "No limit"
    /// stays, and `timedThinkingSeconds` stands in for it while Timed is on.
    func setHomeTimed(_ on: Bool) {
        setQuickGame(on)
    }

    /// The countdown in seconds while the game is timed and voice is on, else
    /// nil. A silent game uses its own fixed deadlines.
    var homeTimeSeconds: Int? {
        homeShowsTimeRow ? timedThinkingSeconds : nil
    }

    /// Home shows the row only while the countdown is on and voice is on: a
    /// silent timed game has its own fixed deadlines, the preset does not apply.
    var homeShowsTimeRow: Bool { settings.quickGame && isHomeVoiceOn }

    /// Timed with voice off: the tile says the time is short, with no number.
    var homeTimedIsSilentShort: Bool { settings.quickGame && !isHomeVoiceOn }

    /// Home shows the volume row only while voice is on.
    var homeShowsVolumeRow: Bool { isHomeVoiceOn }

    /// Home keeps difficulty and the question count for a classic game: a
    /// round with kids is set by its age and topic.
    var homeShowsClassicRows: Bool { !isFamilyModeOn }

    /// #257.4: asks for the microphone and speech recognition behind the Voice tile.
    func makeHomeVoicePermission() -> HomeVoicePermission {
        HomeVoicePermission(audio: audioService, speech: silenceDetectionService) { [weak self] in
            self?.trackAnalytics($0)
        }
    }

    /// A tile was touched: the attention animation is spent for good.
    func homeTileTouched() {
        persistenceStore.markHomeTilesTouched()
    }
}
