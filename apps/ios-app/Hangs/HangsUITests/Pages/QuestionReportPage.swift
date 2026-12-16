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
    /// On a loaded runner (CI run 49196343538: RS-53a and RS-53c failed, the
    /// same flows pass in ~25 s locally) the ⋯ menu pops open with an
    /// animation: its row exists before it has a valid hit point ("activation
    /// point invalid"), and a tap that lands while the menu is closing opens
    /// nothing. So wait on state (the row is hittable), and if the sheet still
    /// did not come up, reopen the menu once — the player's equivalent is
    /// simply tapping ⋯ again.
    func open(scenario: String) {
        XCTAssertTrue(moreMenu.waitForExistence(timeout: 5), "\(scenario): question.moreMenu missing")
        for attempt in 1 ... 2 {
            moreMenu.waitAndTap()
            XCTAssertTrue(entry.waitForExistence(timeout: 10), "\(scenario): the ⋯ menu has no Report question row")
            let hittable = XCTNSPredicateExpectation(predicate: NSPredicate(format: "isHittable == true"), object: entry)
            XCTAssertEqual(XCTWaiter.wait(for: [hittable], timeout: 10), .completed, "\(scenario): the Report question row never became tappable")
            entry.waitAndTap()
            if sendButton.waitForExistence(timeout: 5) { return }
            if attempt == 1, entry.exists { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.95)).tap() }
        }
        XCTFail("\(scenario): the report sheet did not open")
    }

    /// Wait until the sheet is gone (Send and Cancel both close it at once).
    func waitForSheetToClose(scenario: String) {
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: sendButton)
        XCTAssertEqual(XCTWaiter.wait(for: [gone], timeout: 5), .completed, "\(scenario): the report sheet stayed open")
    }
}
