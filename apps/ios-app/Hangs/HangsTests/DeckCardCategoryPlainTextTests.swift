//
//  DeckCardCategoryPlainTextTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-11). WHY: the category on the question card was a white
//  pill and read as a button next to Repeat. It is a plain label now: no fill, and
//  the card's own ink (the colour the card style picked for contrast on its fill),
//  so no tap target is implied and every category colour stays readable.
//

import SwiftUI
import Testing
import ViewInspector
@testable import Hangs

@MainActor
@Suite("Deck card category is plain text, not a pill (#257)")
struct DeckCardCategoryPlainTextTests {
    @Test("the name has no background and no capsule: nothing that looks tappable")
    func noPill() async throws {
        let chip = HangsCategoryChip(name: "Geography", identifier: "question.category")
        try await ViewHosting.host(chip) {
            let tree = try chip.inspect()
            let text = try tree.find(ViewType.Text.self)
            #expect(throws: (any Error).self) { try text.background() }
            #expect(tree.findAll(ViewType.Shape.self).isEmpty, "no capsule drawn")
            #expect(try text.string() == "GEOGRAPHY")
        }
    }

    @Test("the name takes the card's ink: no colour of its own, so contrast follows the card style")
    func inheritsCardInk() async throws {
        let chip = HangsCategoryChip(name: "Sports")
        try await ViewHosting.host(chip) {
            let text = try chip.inspect().find(ViewType.Text.self)
            #expect(throws: (any Error).self) { try text.foregroundColor() }
            #expect((try? text.attributes().foregroundColor()) == nil)
        }
    }
}
