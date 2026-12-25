//
//  QuizViewModel+PlayStyle.swift
//  Hangs
//
//  #253 / #257.6: how the player plays is set on Home (#257.3: the Voice and
//  Timed tiles, the With kids switch); the start setup before Home is gone.
//

import Foundation

extension QuizViewModel {
    /// The Home "All quiz settings" disclosure was opened (#257.3 replaced
    /// the "How you play" card; the event keeps its name).
    func playSettingsOpened() {
        trackAnalytics(.homePlaySettingsOpened)
    }
}
