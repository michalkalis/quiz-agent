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

    /// "Timed" is the quick game. A saved "No limit" cannot stay with a
    /// countdown on, so it becomes the default preset.
    func setHomeTimed(_ on: Bool) {
        setQuickGame(on)
        if on, !Self.homeTimeOptions.contains(settings.thinkingTime) {
            settings.thinkingTime = QuizSettings.defaultThinkingTime
        }
    }

    /// The countdown in seconds while the game is timed with a limit and voice
    /// is on, else nil. A silent game uses its own fixed deadlines.
    var homeTimeSeconds: Int? {
        homeShowsTimeRow && settings.thinkingTime > 0 ? settings.thinkingTime : nil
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

    /// A tile was touched: the attention animation is spent for good.
    func homeTileTouched() {
        persistenceStore.markHomeTilesTouched()
    }
}
