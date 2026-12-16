//
//  QuestionReportPage.swift
//  HangsUITests
//
//  Page Object for #255 (players can report a problem with a question): the
//  quiz ⋯ menu's "Report question" row, the report sheet and the thank-you
//  notice that appears over the quiz after Send.
//

import XCTest

struct QuestionReportPage {
    let app: XCUIApplication

    /// The quiz toolbar's ⋯ menu (question and result screens).
    var moreMenu: XCUIElement {
        app.buttons["question.moreMenu"]
    }

    /// "Report question", the menu's top row.
    var entry: XCUIElement {
        app.buttons["report.entry"]
    }

    var sendButton: XCUIElement {
        app.buttons["report.send"]
    }

    var cancelButton: XCUIElement {
        app.buttons["report.cancel"]
    }

    func reason(_ key: String) -> XCUIElement {
        app.buttons["report.reason.\(key)"]
    }

    /// The thank-you over the quiz. Queried across element types: it is a
    /// combined accessibility element, not a button.
    var notice: XCUIElement {
        app.descendants(matching: .any)["report.notice"]
    }

    /// ⋯ → "Report question" → the sheet is up (its Send is there).
    ///
    /// On a loaded runner the ⋯ menu pops open with an animation: its row
    /// exists before its frame settles, and a tap that lands while the menu is
    /// still moving or already closing opens nothing. Asking whether the row
    /// is hittable is no way to wait: that query itself fails the test while
    /// the frame is unsettled (release run 49754047116, RS-53a and RS-53c). So
    /// wait until the row stands still, tap its middle, and if the sheet did
    /// not come up, close the menu and open it again — the player's equivalent
    /// is simply tapping ⋯ again.
    func open(scenario: String) {
        XCTAssertTrue(moreMenu.waitForExistence(timeout: 5), "\(scenario): question.moreMenu missing")
        for _ in 1 ... 3 {
            if !entry.exists { moreMenu.waitAndTap() }
            if entry.waitForExistence(timeout: 10), entry.waitForSettledFrame() {
                entry.tapAtCenter()
                if sendButton.waitForExistence(timeout: 5) { return }
            }
            if entry.exists { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.95)).tap() }
        }
        XCTFail("\(scenario): the report sheet did not open")
    }

    /// Wait until the sheet is gone (Send and Cancel both close it at once).
    func waitForSheetToClose(scenario: String) {
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: sendButton)
        XCTAssertEqual(XCTWaiter.wait(for: [gone], timeout: 5), .completed, "\(scenario): the report sheet stayed open")
    }
}
