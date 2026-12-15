//
//  RSQuickNoteTests.swift
//  HangsUITests
//
//  RS-57 from docs/testing/regression-scenarios.md: the quick game's "Skipped,
//  correct: X" note is dismissed by a real tap or a short swipe.
//
import XCTest

final nonisolated class RSQuickNoteTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-57 — A tap or a short swipe dismisses the quick-game note

    // Regression guarded (founder 2026-12-10): the note floats in a zero-height
    // overlay, so a tap on it could fall through. A real touch must land on the
    // note and remove it. The test asserts only what the player sees: the note
    // shows, then it is gone. It does not time the gesture against the 4 s
    // auto-hide (a wall-clock bound fails on a slow runner), so the timer alone
    // could also make a run pass (a dismissal by touch is not told apart from
    // the timer here). A touch outside the note must
    // still reach the answers underneath.
    @MainActor
    func testRS57QuickNoteDismissedByTapAndSwipe() async throws {
        let app = RSFlow.launch()
        let home = HomePage(app: app)
        home.assertVisible()
        home.setTile("voice", on: false, scenario: "RS-57")
        home.setTile("timed", on: true, scenario: "RS-57")
        let question = RSFlow.startQuiz(app)

        // a) a tap
        try skipAndShowNote(question, scenario: "RS-57 tap")
        question.quickSkipNote.waitAndTap()
        assertGone(question.quickSkipNote, scenario: "RS-57 tap")

        // b) a short swipe up
        try skipAndShowNote(question, scenario: "RS-57 swipe")
        let note = question.quickSkipNote
        note.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.7))
            .press(forDuration: 0.05, thenDragTo: note.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: -0.4)))
        assertGone(question.quickSkipNote, scenario: "RS-57 swipe")
        RSFlow.assertAlive(app, "RS-57")
    }

    // The note sits over the question without taking the answers' touches: with
    // it up over a multiple-choice question, a tap on an option still submits.
    @MainActor
    func testRS57cQuickNoteLeavesAnswerTilesTappable() async throws {
        let app = RSFlow.launch(["--ui-test-mcq-after-answer"])
        let home = HomePage(app: app)
        home.assertVisible()
        home.setTile("voice", on: false, scenario: "RS-57c")
        home.setTile("timed", on: true, scenario: "RS-57c")
        let question = RSFlow.startQuiz(app)

        try skipAndShowNote(question, scenario: "RS-57c")
        XCTAssertTrue(question.option("b").waitForExistence(timeout: 10), "RS-57c: no answer tile under the note")
        question.option("b").waitAndTap()

        ResultPage(app: app).waitForResult(timeout: 8)
        RSFlow.assertAlive(app, "RS-57c")
    }

    @MainActor
    private func skipAndShowNote(_ question: QuestionPage, scenario: String) throws {
        XCTAssertTrue(question.skipButton.waitForExistence(timeout: 5), "\(scenario): question.skip missing")
        question.skipButton.waitAndTap()
        XCTAssertTrue(
            question.quickSkipNote.waitForExistence(timeout: 10),
            "\(scenario): the quick-game note did not show after a skip"
        )
    }

    /// The note disappears; the wait is generous because a slow runner may
    /// need seconds to deliver the touch and redraw.
    @MainActor
    private func assertGone(_ note: XCUIElement, scenario: String) {
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: note)
        XCTAssertEqual(XCTWaiter.wait(for: [gone], timeout: 15), .completed, "\(scenario): the note stayed after the gesture")
    }
}
