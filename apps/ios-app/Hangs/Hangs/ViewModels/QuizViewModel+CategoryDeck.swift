//
//  QuizViewModel+CategoryDeck.swift
//  Hangs
//
//  #224.6 — Home category picker analytics.
//

import Foundation

extension QuizViewModel {
    func categoryPickerOpened(from source: CategoryPickerSource) {
        analytics.track(.homeCategoryPickerOpened(source: source))
    }
}
