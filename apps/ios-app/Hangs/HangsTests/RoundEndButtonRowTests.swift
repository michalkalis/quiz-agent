//
//  RoundEndButtonRowTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-11). WHY: the two round-end buttons stacked took half the
//  screen under the list; side by side they read as one choice, like Answer + Next
//  on the question. And the word in quotes on a live button must be what the
//  player says: "Next quiz" is started by "next" (say the whole title and it works
//  too, but nobody does), so the quote shows the short word.
//

import SwiftUI
import Testing
import ViewInspector
@testable import Hangs

@MainActor
@Suite("Round end buttons side by side, quoted word is the spoken one (#257)")
struct RoundEndButtonRowTests {
    private func makeViewModel() -> QuizViewModel {
        QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
    }

    @Test("the main button and Home are two children of ONE row, the main one first")
    func sideBySide() async throws {
        let vm = makeViewModel()
        let view = RoundEndButtonRow(viewModel: vm, homeIdentifier: "x.home") {
            RoundEndNextButton(viewModel: vm) {}.accessibilityIdentifier("x.next")
        }
        try await ViewHosting.host(view) {
            let row = try view.inspect().hStack()
            #expect(row.count == 2, "one row, two buttons")
            #expect(try row.view(RoundEndNextButton.self, 0).accessibilityIdentifier() == "x.next")
            // #263.5: Home sits inside the level-reading wrapper, so it is found by its identifier, still in the row's second slot.
            _ = try row.find(viewWithAccessibilityIdentifier: "x.home")
        }
    }

    @Test("a friend's round: Send to a friend (any main button) sits beside Home too")
    func anyMainButtonSitsBesideHome() async throws {
        let vm = makeViewModel()
        let view = RoundEndButtonRow(viewModel: vm, homeIdentifier: "x.home") {
            HangsPrimaryButton(title: "Send to a friend", icon: "square.and.arrow.up", singleLineTitle: true) {}
                .accessibilityIdentifier("x.send")
        }
        try await ViewHosting.host(view) {
            let row = try view.inspect().hStack()
            #expect(row.count == 2)
            #expect(try row.view(HangsPrimaryButton.self, 0).accessibilityIdentifier() == "x.send")
            // #263.5: Home sits inside the level-reading wrapper, so it is found by its identifier, still in the row's second slot.
            _ = try row.find(viewWithAccessibilityIdentifier: "x.home")
        }
    }

    private func texts(_ state: LivingVoiceButtonState) async throws -> [String] {
        let view = LivingVoiceButton(
            title: "Next quiz", spokenTitle: "Next (the spoken word at the round end)", state: state, forceStill: true
        ) {}
        var out: [String] = []
        try await ViewHosting.host(view) {
            out = try view.inspect().findAll(ViewType.Text.self).compactMap { try? $0.string() }
        }
        return out
    }

    @Test("live: the quote holds the short spoken word; idle: the full title, no quotes")
    func spokenWordOnlyWhenLive() async throws {
        for state in [LivingVoiceButtonState.listening, .recognized] {
            let shown = try await texts(state)
            #expect(shown.contains { $0.contains("“Next”") }, "\(state): \(shown)")
            #expect(!shown.contains { $0.contains("Next quiz") }, "\(state): \(shown)")
        }
        for state in [LivingVoiceButtonState.idle, .disabled] {
            let shown = try await texts(state)
            #expect(shown.contains("Next quiz"), "\(state): \(shown)")
            #expect(!shown.contains { $0.contains("“") }, "\(state): \(shown)")
        }
    }

    // WHY: every word on a live button must really fire the command on that screen.
    @Test("the short word of each language is a word the round end accepts for next")
    func shortWordIsAcceptedAtRoundEnd() throws {
        let expected: [(code: String, language: CommandLanguage, word: String)] = [
            ("en", .english, "Next"), ("sk", .slovak, "Ďalší"), ("cs", .czech, "Další"), ("uk", .ukrainian, "Далі"),
        ]
        for item in expected {
            let bundle = try #require(Bundle.main.path(forResource: item.code, ofType: "lproj").flatMap(Bundle.init(path:)))
            let value = bundle.localizedString(forKey: "Next (the spoken word at the round end)", value: nil, table: nil)
            #expect(value == item.word, "\(item.code)")
            let folded = VoiceCommandMatcher.normalize(value, language: item.language)
            #expect(VoiceCommandLexicon.roundEndNextVariants(for: item.language).contains(folded), "\(item.code): \(folded)")
        }
    }
}
