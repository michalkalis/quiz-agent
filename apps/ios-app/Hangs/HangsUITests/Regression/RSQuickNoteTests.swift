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
    // note and remove it clearly before its own 4 s auto-hide (so the test can
    // tell a dismissal from the timer), and a touch outside the note must still
    // reach the answers underneath.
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
        let tapped = Date()
        question.quickSkipNote.tap()
        try assertGone(question.quickSkipNote, since: tapped, scenario: "RS-57 tap")

        // b) a short swipe up
        try skipAndShowNote(question, scenario: "RS-57 swipe")
        let swiped = Date()
        let note = question.quickSkipNote
        note.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.7))
            .press(forDuration: 0.05, thenDragTo: note.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: -0.4)))
        try assertGone(question.quickSkipNote, since: swiped, scenario: "RS-57 swipe")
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
        XCTAssertTrue(question.option("b").waitForExistence(timeout: 3), "RS-57c: no answer tile under the note")
        question.option("b").tap()

        ResultPage(app: app).waitForResult(timeout: 8)
        RSFlow.assertAlive(app, "RS-57c")
    }

    @MainActor
    private func skipAndShowNote(_ question: QuestionPage, scenario: String) throws {
        XCTAssertTrue(question.skipButton.waitForExistence(timeout: 5), "\(scenario): question.skip missing")
        question.skipButton.tap()
        XCTAssertTrue(
            question.quickSkipNote.waitForExistence(timeout: 10),
            "\(scenario): the quick-game note did not show after a skip"
        )
    }

    /// Gone within 1.5 s of the gesture and less than 3 s after it started,
    /// well under the note's 4 s auto-hide, so the timer cannot pass for the touch.
    @MainActor
    private func assertGone(_ note: XCUIElement, since start: Date, scenario: String) throws {
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: note)
        XCTAssertEqual(XCTWaiter.wait(for: [gone], timeout: 1.5), .completed, "\(scenario): the note stayed after the gesture")
        XCTAssertLessThan(Date().timeIntervalSince(start), 3, "\(scenario): too slow to tell a dismissal from the 4 s auto-hide")
    }
}
