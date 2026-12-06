//
//  QuestionPage.swift
//  HangsUITests
//
//  Page Object for the Question screen.
//

import XCTest

struct QuestionPage {
    let app: XCUIApplication

    var questionText: XCUIElement {
        app.staticTexts["question.text"]
    }

    /// The Record button (non-recording state). The redesign (#52) renamed the
    /// old `question.micButton` to the semantic `question.record` / `question.stop`
    /// pair that toggles with state; RS taps Record to enter `.recording`.
    var recordButton: XCUIElement {
        app.buttons["question.record"]
    }

    var stopButton: XCUIElement {
        app.buttons["question.stop"]
    }

    var skipButton: XCUIElement {
        app.buttons["question.skip"]
    }

    /// Hidden state probe (DEBUG only). Returns the current QuizState case name.
    var stateLabel: XCUIElement {
        app.staticTexts["question.state"]
    }

    /// "1/10" — which question of the round is up.
    var counter: XCUIElement {
        app.staticTexts["question.counter"]
    }

    var closeButton: XCUIElement {
        app.buttons["question.closeButton"]
    }

    /// Inline error banner (`viewModel.errorMessage`). Queried across element
    /// types: it is an HStack with a warning glyph and a Text, not a button.
    var errorBanner: XCUIElement {
        app.descendants(matching: .any)["question.errorBanner"]
    }

    /// Typed-answer entry (QuestionVoiceFooter): keyboard toggle, field, send.
    var textInputToggle: XCUIElement {
        app.buttons["question.textInputToggle"]
    }

    var textField: XCUIElement {
        app.descendants(matching: .any)["question.textField"]
    }

    var textSubmit: XCUIElement {
        app.buttons["question.textSubmit"]
    }

    /// Free tier split (2026-11-21): the once-a-month "voice answers used up"
    /// notice and its quiet Trubbo Plus link.
    var voiceLimitNotice: XCUIElement {
        app.staticTexts["question.voiceLimitNotice"]
    }

    var voiceLimitPlusLink: XCUIElement {
        app.buttons["question.voiceLimitPlus"]
    }

    /// #256 voice-only limit: the notice's "More voice" button (the paywall).
    var voiceLimitMoreVoice: XCUIElement {
        app.buttons["question.voiceLimitMoreVoice"]
    }

    /// Current value of the hidden state probe ("" when the probe is absent,
    /// e.g. on Home).
    var stateValue: String {
        stateLabel.exists ? stateLabel.label : ""
    }

    /// A multiple-choice option card by its option key ("a"…"d").
    func option(_ key: String) -> XCUIElement {
        app.buttons["mcq.option.\(key)"]
    }

    /// The docked ANSWER ListenBar (#125 — replaced the old listening pill).
    /// Queried across element types: the caption is a combined a11y element,
    /// not a button.
    ///
    /// #132 Track B docked the think-phase countdown in the SAME `listen-bar`
    /// element ("THINK — LISTENING IN N S"), so the identifier alone no longer
    /// tells "the mic is live" from "the mic is about to go live". Match the
    /// answer-mode caption instead — it is the only one that opens with
    /// "Listening…" (command mode reads "LISTENING FOR COMMANDS" / "LISTENING").
    ///
    /// Case-INSENSITIVE since #171 Track I: the bar uppercases its caption with
    /// `.textCase(.uppercase)`, a display modifier that never reaches the a11y
    /// label, and the MCQ caption's source key is now mixed case ("Listening —
    /// say A–D or the answer"). Matching the rendered casing made this page
    /// object silently blind to the MCQ bar.
    ///
    /// #185 track F (F2): the answer bar now leads with its STATE —
    /// "Listening…" until speech is heard, "Hearing you…" after — and the
    /// instruction follows it. Both mean the mic is live for the answer.
    /// TF build 90: on the retry after an empty answer it leads with "Didn't
    /// catch that" instead, the mic open all the same.
    var answerListenBarExists: Bool {
        app.descendants(matching: .any).matching(Self.answerListenBarPredicate).count > 0
    }

    private static let answerListenBarPredicate = NSPredicate(
        format: "identifier == %@ AND (label BEGINSWITH[c] %@ OR label BEGINSWITH[c] %@ OR label BEGINSWITH[c] %@)",
        "listen-bar", "listening…", "capturing…", "didn't catch that"
    )

    /// Wait for the question screen to appear (question.text must exist).
    func waitForQuestion(timeout: TimeInterval = 10) {
        XCTAssertTrue(
            questionText.waitForExistence(timeout: timeout),
            "QuestionPage: question.text not found within \(timeout)s"
        )
    }

    /// Wait for a specific state value in the hidden state probe.
    func waitForState(_ state: String, timeout: TimeInterval = 10) {
        let predicate = NSPredicate(format: "label == %@", state)
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: stateLabel)
        let result = XCTWaiter.wait(for: [expectation], timeout: timeout)
        XCTAssertEqual(result, .completed, "QuestionPage: timed out waiting for state '\(state)', probe reads '\(stateValue)'")
    }

    /// Wait until the probe reads any of `states`. Returns the state it landed
    /// on ("" on timeout) so the caller can assert on the exact branch.
    @discardableResult
    func waitForState(in states: [String], timeout: TimeInterval = 10) -> String {
        let predicate = NSPredicate(format: "label IN %@", states)
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: stateLabel)
        let result = XCTWaiter.wait(for: [expectation], timeout: timeout)
        XCTAssertEqual(result, .completed, "QuestionPage: timed out waiting for one of \(states), probe reads '\(stateValue)'")
        return stateValue
    }

    /// Wait until the probe reads anything BUT `state` (e.g. leaving `recording`).
    func waitForStateToLeave(_ state: String, timeout: TimeInterval = 10) {
        let predicate = NSPredicate(format: "label != %@", state)
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: stateLabel)
        let result = XCTWaiter.wait(for: [expectation], timeout: timeout)
        XCTAssertEqual(result, .completed, "QuestionPage: still in '\(state)' after \(timeout)s")
    }

    /// Label of the ANSWER ListenBar (nil while the bar is absent or in a
    /// non-answer mode). Same case-insensitive match as `answerListenBarExists`.
    var answerListenBarLabel: String? {
        let bar = app.descendants(matching: .any).matching(Self.answerListenBarPredicate).firstMatch
        return bar.exists ? bar.label : nil
    }
}
