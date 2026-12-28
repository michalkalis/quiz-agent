//
//  HomePage.swift
//  HangsUITests
//
//  Page Object for the Home screen.
//

import XCTest

struct HomePage {
    let app: XCUIApplication

    var startQuizButton: XCUIElement {
        app.buttons["home.startQuiz"]
    }

    /// #257.3: a Home tile ("voice", "timed"). A switch with a picture; its
    /// value reads "On" or "Off" (the UI tests pin English).
    func tile(_ name: String) -> XCUIElement {
        app.descendants(matching: .any)["home.tile.\(name)"]
    }

    func tileIsOn(_ name: String) -> Bool {
        (tile(name).value as? String) == "On"
    }

    /// Taps a tile only when it is not already in the wanted state, then checks it.
    func setTile(_ name: String, on: Bool, scenario: String) {
        XCTAssertTrue(tile(name).waitForExistence(timeout: 5), "\(scenario): home.tile.\(name) missing")
        if tileIsOn(name) != on { tile(name).waitAndTap() }
        XCTAssertEqual(tileIsOn(name), on, "\(scenario): the \(name) tile did not turn \(on ? "on" : "off")")
    }

    /// #257.3: the quiet "With kids" switch above the category row.
    var kidsSwitch: XCUIElement {
        app.descendants(matching: .any)["home.kids"]
    }

    /// Flips the switch where the control itself sits (the trailing end of
    /// the row): the row's centre is its label, and a tap there depends on
    /// how the runtime hit-tests a Toggle row (red on CI, green locally).
    /// `expecting` is what the flip must bring up (the age sheet's first band).
    /// A tap that lands while Home is still settling on a slow runner is
    /// lost without a trace (the switch just stays off), so the flip is
    /// repeated once when the expected element does not show.
    func flipKidsSwitch(expecting: XCUIElement? = nil) {
        for attempt in 1 ... 2 {
            if !kidsSwitch.isHittable { app.swipeUp() }
            kidsSwitch.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
            guard let expecting, attempt == 1 else { return }
            if expecting.waitForExistence(timeout: 5) { return }
        }
    }

    /// Opens "All quiz settings" (question count, language, when to show answers).
    func openAllSettings(scenario: String) {
        let toggle = app.buttons["home.allSettings"]
        if !toggle.isHittable { app.swipeUp() }
        XCTAssertTrue(toggle.waitForExistence(timeout: 10), "\(scenario): home.allSettings missing")
        toggle.waitAndTap()
    }

    /// TestFlight build 90 (Home A1): the gear at the top opens Settings.
    var settingsButton: XCUIElement {
        app.buttons["home.settings"]
    }

    /// While a start is in flight, Start turns into this Cancel control.
    var cancelStartButton: XCUIElement {
        app.buttons["home.cancelStart"]
    }

    /// Cancel can be used: it stands still inside the screen and is enabled.
    /// Not an `isHittable` wait: on a slow runner that query itself fails the
    /// test while the button's frame is settling ("activation point invalid").
    func cancelStartIsUsable(timeout: TimeInterval = 3) -> Bool {
        guard cancelStartButton.waitForSettledFrame(timeout: timeout), cancelStartButton.exists else { return false }
        return cancelStartButton.isEnabled && app.windows.firstMatch.frame.contains(cancelStartButton.frame)
    }

    /// "Create your own pack" — opens the same order sheet as Settings.
    var createPackButton: XCUIElement {
        app.buttons["home.createPack"]
    }

    /// #200: the play control on the first pack card under "my packs".
    var packPlayButton: XCUIElement {
        app.buttons["home.myPacks.play"].firstMatch
    }

    /// #200: "Played N / M" on a pack card this phone has started.
    var packProgress: XCUIElement {
        app.staticTexts["home.myPacks.progress"].firstMatch
    }

    /// Home's "Show all" under the packs, then the first Start quiz of the list.
    func openMyPacks() -> XCUIElement {
        let showAll = app.buttons["home.myPacks.showAll"]
        var swipes = 0
        while !(showAll.waitForExistence(timeout: 2) && showAll.frame.maxY < startQuizButton.frame.minY - 8), swipes < 6 {
            app.scrollViews.firstMatch.swipeUp()
            swipes += 1
        }
        showAll.waitAndTap()
        return app.buttons["myPacks.startQuiz"].firstMatch
    }

    /// #205: the daily challenge card's play pill (not played yet).
    var dailyPlayButton: XCUIElement {
        app.buttons["home.daily.play"]
    }

    /// #205: the played daily challenge card (opens its round end).
    var dailyOpenButton: XCUIElement {
        app.buttons["home.daily.open"]
    }

    /// #236: "Štart s deťmi", Home's start in the family mode.
    var startFamilyButton: XCUIElement {
        app.buttons["home.startFamily"]
    }

    /// #236: an age band in the first-flip sheet ("kids_4_6").
    func familyBand(_ band: String) -> XCUIElement {
        app.buttons["family.band.\(band)"]
    }

    /// The "Create your own pack" row closes the packs card, below the setup
    /// rows (Home order since #257.3), so on a phone it starts
    /// off screen: scroll Home until it is there.
    func revealCreatePack(maxSwipes: Int = 3) -> XCUIElement {
        let row = createPackButton
        var swipes = 0
        while !row.waitForExistence(timeout: 2), swipes < maxSwipes {
            app.scrollViews.firstMatch.swipeUp()
            swipes += 1
        }
        return row
    }

    /// Tap the Start Quiz button and return immediately (caller waits for destination).
    func tapStartQuiz() {
        startQuizButton.waitAndTap()
    }

    /// Assert the home screen is visible by checking the Start Quiz button exists.
    func assertVisible(timeout: TimeInterval = 5) {
        XCTAssertTrue(
            startQuizButton.waitForExistence(timeout: timeout),
            "HomePage: home.startQuiz button not found"
        )
    }
}
