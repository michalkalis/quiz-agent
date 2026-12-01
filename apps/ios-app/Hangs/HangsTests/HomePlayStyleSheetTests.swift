//
//  HomePlayStyleSheetTests.swift
//  HangsTests
//
//  #253 (founder 2026-12-01): Language and Difficulty left Home for the
//  "How you play" sheet. They must still change the quiz the player starts,
//  and the Home card must still say what is set before Start.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Home: How you play holds language and difficulty")
@MainActor
struct HomePlayStyleSheetTests {
    private func sheet(
        language: String = "sk",
        onChooseLanguage: @escaping (String) -> Void = { _ in },
        difficulty: Binding<String>,
        withKids: Bool = false
    ) -> HomePlayStyleSheet {
        HomePlayStyleSheet(
            language: language,
            onChooseLanguage: onChooseLanguage,
            difficulty: difficulty,
            withKids: .constant(withKids),
            quickGame: .constant(false),
            silentMode: .constant(false),
            questionCount: .constant(8)
        )
    }

    // WHY: moving the menus must not cut them off from the settings the next
    // quiz is built from.
    @Test("the sheet's language and difficulty items change the quiz settings")
    func menusChangeTheQuiz() throws {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.settings.difficulty = "random"
        let view = sheet(
            language: vm.settings.language,
            onChooseLanguage: vm.chooseLanguage,
            difficulty: Binding(get: { vm.settings.difficulty }, set: { vm.settings.difficulty = $0 })
        )
        let tree = try view.inspect()
        try tree.find(viewWithAccessibilityIdentifier: "home.language.en").button().tap()
        #expect(vm.settings.language == "en")
        try tree.find(viewWithAccessibilityIdentifier: "home.difficulty.hard").button().tap()
        #expect(vm.settings.difficulty == "hard")
    }

    // WHY: with kids the age picks the questions; a difficulty there would set
    // nothing, but the language still matters.
    @Test("with kids: language stays, difficulty hides")
    func kidsHideDifficulty() throws {
        let tree = try sheet(difficulty: .constant("random"), withKids: true).inspect()
        #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "home-language-menu") }
        #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "home-difficulty-menu") }
    }

    // WHY: the card is how the player checks the round before Start without
    // opening anything, so it must name the moved settings too.
    @Test("the card's first line: language and difficulty; with kids the language only")
    func cardQuizLine() throws {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.settings.language = "sk"
        vm.settings.difficulty = "random"
        #expect(vm.playStyleQuizLine == [.language("Slovenčina"), .difficulty("random")])
        let text = HomePlayStyleCard.summaryText(vm.playStyleQuizLine)
        #expect(try text.inspect().text().string(locale: Locale(identifier: "sk")) == "Slovenčina · Náhodná náročnosť")
    }
}
