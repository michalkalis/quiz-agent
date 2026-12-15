//
//  ProfilePage.swift
//  HangsUITests
//
//  #213.4: the Profile screen: the stat cards, the gear to Settings and the
//  row to My packs. Since 2026-12-10 it opens from the button at Home's top
//  left (no tab bar). #213.5: the recap banner
//  and its story.
//

import XCTest

struct ProfilePage {
    let app: XCUIApplication

    /// Home's top-left button.
    var profileButton: XCUIElement {
        app.buttons["home.profile"]
    }

    /// The native back button of the pushed screen (system UI the app cannot tag).
    var backButton: XCUIElement {
        app.navigationBars.buttons.element(boundBy: 0) // a11y-id: system back button
    }

    var settingsButton: XCUIElement {
        app.buttons["profile.settings"]
    }

    /// #216.3: every stat card sits behind this row.
    var allStatsButton: XCUIElement {
        app.buttons["profile.allStats"]
    }

    /// #216.3: the newest recap, one card with Share.
    var recapCard: XCUIElement {
        app.descendants(matching: .any)["profile.recap"]
    }

    var recapShare: XCUIElement {
        app.descendants(matching: .any)["recap.share"]
    }

    /// #216.3: "your plan" moved here from Home.
    var planLabel: XCUIElement {
        app.descendants(matching: .any)["home.planLabel"]
    }

    func card(_ kind: String) -> XCUIElement {
        app.descendants(matching: .any)["profile.card.\(kind)"]
    }

    /// Open the Profile from Home and wait for its gear.
    func open(timeout: TimeInterval = 5) {
        XCTAssertTrue(profileButton.waitForExistence(timeout: timeout), "ProfilePage: home.profile not found")
        profileButton.waitAndTap()
        XCTAssertTrue(settingsButton.waitForExistence(timeout: timeout), "ProfilePage: profile.settings not found")
    }

    func openSettings(timeout: TimeInterval = 5) {
        open(timeout: timeout)
        settingsButton.waitAndTap()
    }
}
