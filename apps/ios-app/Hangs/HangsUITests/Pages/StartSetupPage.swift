//
//  StartSetupPage.swift
//  HangsUITests
//
//  Page Object for the start setup before Home (#253).
//

import XCTest

struct StartSetupPage {
    let app: XCUIApplication

    var root: XCUIElement {
        app.descendants(matching: .any)["setup.root"]
    }

    /// Next, or Done on the last question.
    var nextButton: XCUIElement {
        app.buttons["setup.next"]
    }

    /// An answer: `who.this_phone` / `who.kids` / `who.multiplayer`,
    /// `pace.fast` / `pace.explained`, `sound.voice` / `sound.quiet`.
    func option(_ key: String) -> XCUIElement {
        app.buttons["setup.\(key)"]
    }

    /// Picks the answer and moves on, checking Next was off until the pick.
    func answer(_ key: String, scenario: String) {
        let row = option(key)
        XCTAssertTrue(row.waitForExistence(timeout: 5), "\(scenario): setup option \(key) missing")
        XCTAssertFalse(nextButton.isEnabled, "\(scenario): Next was on before a pick")
        row.tap()
        XCTAssertTrue(nextButton.isEnabled, "\(scenario): Next stayed off after picking \(key)")
        nextButton.tap()
    }
}
