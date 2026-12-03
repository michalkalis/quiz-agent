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

    /// "Skip" in the top bar, on every question (2026-12-02).
    var skip: XCUIElement {
        app.buttons["setup.skip"]
    }

    /// The bottom button: "Next", on the last question "Done" (2026-12-02).
    var next: XCUIElement {
        app.buttons["setup.next"]
    }

    /// An answer: `who.this_phone` / `who.kids` / `who.multiplayer`,
    /// `age.kids_4_6` / `age.kids_7_9` / `age.kids_10_12`,
    /// `pace.fast` / `pace.explained`, `sound.voice` / `sound.quiet`.
    func option(_ key: String) -> XCUIElement {
        app.buttons["setup.\(key)"]
    }

    /// Taps the answer; the setup moves on by itself (2026-12-01), so the
    /// row must be gone afterwards unless the question comes back.
    func answer(_ key: String, scenario: String) {
        let row = option(key)
        XCTAssertTrue(row.waitForExistence(timeout: 5), "\(scenario): setup option \(key) missing")
        XCTAssertFalse(row.isSelected, "\(scenario): \(key) was picked in advance")
        row.tap()
    }

    /// Swipes right, back to the previous question, until `target` is on
    /// screen; a CI runner can still be finishing the slide in, which eats a
    /// swipe, so it tries up to three times. Turn-bounded, no fixed sleeps.
    func swipeBack(until target: XCUIElement) -> Bool {
        for _ in 0 ..< 3 {
            root.swipeRight()
            if target.waitForExistence(timeout: 3), target.isHittable { return true }
        }
        return false
    }
}
