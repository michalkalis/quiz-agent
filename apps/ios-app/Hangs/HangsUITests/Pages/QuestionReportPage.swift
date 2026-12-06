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
    func open(scenario: String) {
        XCTAssertTrue(moreMenu.waitForExistence(timeout: 5), "\(scenario): question.moreMenu missing")
        moreMenu.tap()
        XCTAssertTrue(entry.waitForExistence(timeout: 3), "\(scenario): the ⋯ menu has no Report question row")
        entry.tap()
        XCTAssertTrue(sendButton.waitForExistence(timeout: 5), "\(scenario): the report sheet did not open")
    }

    /// Wait until the sheet is gone (Send and Cancel both close it at once).
    func waitForSheetToClose(scenario: String) {
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: sendButton)
        XCTAssertEqual(XCTWaiter.wait(for: [gone], timeout: 5), .completed, "\(scenario): the report sheet stayed open")
    }
}
