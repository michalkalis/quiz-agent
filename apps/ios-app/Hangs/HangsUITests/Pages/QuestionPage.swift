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

    /// The quick game's "Skipped, correct: X" note over the next question
    /// (a button for VoiceOver, so queried across element types).
    var quickSkipNote: XCUIElement {
        app.descendants(matching: .any)["question.quickSkipNote"]
    }

    /// #267: plays only the clip of a sound question.
    var playSoundButton: XCUIElement {
        app.buttons["question.playSound"]
    }

    /// #267: "The sound didn't load, so here's another question."
    var soundReplacedNote: XCUIElement {
        app.descendants(matching: .any)["question.soundReplacedNote"]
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

    /// The answer mic is live. #257.2: the hint bar is gone, so the one surface
    /// that says it is the pink "Listening…" button, `question.stop` (tapping it
    /// ends the recording). Kept under its old name: RS scenarios read it as
    /// "the mic is live", not as a bar.
    var answerListenBarExists: Bool {
        stopButton.exists
    }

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

    /// Wait until the counter reads `label` ("2/5"): the round has reached
    /// that question, not merely kept the previous one on screen.
    func waitForCounter(_ label: String, timeout: TimeInterval = 20, scenario: String) {
        let reached = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", label), object: counter)
        XCTAssertEqual(
            XCTWaiter.wait(for: [reached], timeout: timeout), .completed,
            "\(scenario): the counter reads '\(counter.exists ? counter.label : "-")', expected '\(label)'"
        )
    }

    /// Skip, then wait until the round has moved on: the counter shows another
    /// number, or is gone because the round ended. The old question's text is
    /// still on screen right after a skip, so "the next question exists" would
    /// let the next loop pass tap the outgoing question (#264.2).
    func skipAndWaitForNext(timeout: TimeInterval = 15, scenario: String) {
        XCTAssertTrue(counter.waitForExistence(timeout: timeout), "\(scenario): question.counter missing before the skip")
        let before = counter.label
        skipButton.waitAndTap()
        let moved = XCTNSPredicateExpectation(
            predicate: NSPredicate(format: "exists == false OR label != %@", before), object: counter
        )
        XCTAssertEqual(
            XCTWaiter.wait(for: [moved], timeout: timeout), .completed,
            "\(scenario): the counter still reads '\(before)' after the skip"
        )
    }
}
