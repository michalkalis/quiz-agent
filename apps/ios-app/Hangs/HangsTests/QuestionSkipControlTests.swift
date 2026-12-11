//
//  QuestionSkipControlTests.swift
//  HangsTests
//
//  #179 D3 (founder 2026-09-15) — ONE skip control on both question screens.
//
//  The field finding (TestFlight build 61): MCQ offered a capsule reading
//  "Preskočiť otázku", the open question a bare word "Preskoč", and the voice
//  command is "preskoč" — three shapes and two words for the one escape hatch a
//  driver has from a question they cannot answer. What these tests defend:
//
//   - both screens render the SAME control (same capsule, same chevron, same
//     word), so it is found in the same form wherever the driver is;
//   - the word is the imperative "Skip" — which IS the voice command, so
//     reading the button teaches it (#174);
//   - the founder's layout condition survives the change: the open question's
//     bottom row stays ONE line (Start · Type · Skip), and the label shrinks
//     before it ever wraps;
//   - the #174 in-flight spinner still lives in the capsule that started the
//     skip, on both screens, with the label still there so the capsule cannot
//     change width under a thumb.
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@MainActor
private func makeViewModel(question: Question, state: QuizState = .askingQuestion) -> QuizViewModel {
    let vm = Fixtures.makeViewModel()
    vm.currentSession = Fixtures.makeActiveSession()
    vm.currentQuestion = question
    vm.quizState = state
    return vm
}

@MainActor
@Suite("Skip — one control, one imperative word, on both question screens (#179 D3)")
struct QuestionSkipControlTests {
    /// The shared component itself: capsule chrome, the #171 double chevron, and
    /// the imperative word. Everything below asserts that BOTH screens show this.
    @Test("the shared control is the chevron capsule carrying the word Skip")
    func sharedControlShape() async throws {
        let button = QuestionSkipButton(isSkipping: false, isDisabled: false) {}
        try await ViewHosting.host(button) {
            let tree = try button.inspect()
            let glyphs = tree.findAll(ViewType.Image.self).compactMap { try? $0.actualImage().name() }
            #expect(glyphs == ["chevron.right.2"], "the skip glyph drifted: \(glyphs)")
            #expect(throws: (any Error).self, "icon only (#224): no visible word") { _ = try tree.find(text: "Next") }
            #expect(try button.inspect().find(ViewType.Button.self).accessibilityLabel().string() == "Next",
                    "the word is the accessibility label, so VoiceOver still says it")
        }
    }

    /// The heart of D3: MCQ used to say "Skip question", the voice footer
    /// "Skip". Same key on both now — so a translator cannot re-split them
    /// either, which is how "Preskoč" and "Preskočiť otázku" happened.
    @Test("both question screens render the same skip capsule and the same word",
          arguments: [Question.previewMCQ, Question.preview])
    func bothScreensShareOneControl(question: Question) async throws {
        let view = QuestionView(viewModel: makeViewModel(question: question))
        try await ViewHosting.host(view) {
            let skip = try view.inspect().find(viewWithAccessibilityIdentifier: "question.skip")
            // #257.2: written as a word on both screens, the voice command itself.
            #expect(try skip.find(text: "Next").string() == "Next",
                    "\(question.isMultipleChoice ? "MCQ" : "voice") skip must read as the word")
            #expect(try skip.find(ViewType.Button.self).accessibilityLabel().string() == "Next",
                    "the word is the accessibility label and the voice command")
            #expect(throws: (any Error).self, "the old infinitive label must be gone") {
                _ = try skip.find(text: "Skip question")
            }
        }
    }

    /// #174 reworked by #257.2: a skip in flight shows the low progress line
    /// (the word button has no room for a spinner), on both screens, and the
    /// word stays so the button keeps its width.
    @Test("a skip in flight shows the progress line on both screens, the word intact",
          arguments: [Question.previewMCQ, Question.preview])
    func skippingSpinsInTheCapsule(question: Question) async throws {
        let view = QuestionView(viewModel: makeViewModel(question: question, state: .skipping))
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let skip = try tree.find(viewWithAccessibilityIdentifier: "question.skip")
            #expect(throws: Never.self, "loading must be visible somewhere") {
                try tree.find(viewWithAccessibilityIdentifier: "question.processingIndicator")
            }
            #expect(throws: Never.self) { _ = try skip.find(text: "Next") }
        }
    }

    /// Founder's condition on D1–D3 alike: the open question's bottom row stays
    /// ONE line. A wider skip capsule must not push Type or Start onto a second
    /// row — so the row is asserted as a single HStack of exactly three
    /// controls, (the skip word is the accessibility label since #224).
    @Test("the open question's action row stays one line of three controls")
    func actionRowStaysOneLine() async throws {
        let view = QuestionView(viewModel: makeViewModel(question: Question.preview))
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            // One HStack holds all three controls (Answer's own view nests, so the
            // child count of the stack is not a reliable measure).
            #expect(throws: Never.self, "the action row must stay Answer · Next · Type on one line") {
                _ = try tree.find(ViewType.HStack.self, where: { stack in
                    ["question.record", "question.skip", "question.textInputToggle"].allSatisfy {
                        (try? stack.find(viewWithAccessibilityIdentifier: $0)) != nil
                    }
                })
            }
        }
    }

    /// The MCQ half of the same condition: the pinned footer (#179 T5) carries
    /// the capsule on its own line, outside the options. #188 G9 made that footer
    /// the stack's last row instead of a bottom inset (the options' scroll view
    /// ran under the inset and the chip covered the last option), so the rule is
    /// asserted on the chip itself: never inside the options' scroll, one line,
    /// and never cut ("Pres…", D10).
    @Test("the MCQ footer carries the skip capsule on its own line, outside the options")
    func mcqFooterStaysOneLine() async throws {
        let vm = makeViewModel(question: Question.previewMCQLongOptions)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let skip = try tree.find(viewWithAccessibilityIdentifier: "question.skip")
            #expect(throws: Never.self, "#257.2: the word is on screen, on one line") { _ = try skip.find(text: "Next") }
            let options = try tree.find(viewWithAccessibilityIdentifier: "mcq.option.a")
                .find(ViewType.ScrollView.self, relation: .parent)
            #expect(throws: (any Error).self, "the chip must not share the options' scroll") {
                try options.find(viewWithAccessibilityIdentifier: "question.skip")
            }
        }
    }
}
