//
//  SettingsPage.swift
//  HangsUITests
//
//  Page Object for the Settings → Custom Pack flow (issue #111 T4, reworked
//  for the #138 modal). Covers the full #95 pack-order depth used by
//  RS-pack-nav-start: Profile → Settings → order sheet (form → summary → pay →
//  delivered). The order sheet is ONE modal now, not two pushed screens.
//

import XCTest

struct SettingsPage {
    let app: XCUIApplication

    /// A valid order prompt: any non-empty topic up to 1000 chars (#138).
    static let validPrompt = "A quiz about the history of space exploration"

    // MARK: - Profile → Settings

    /// #213.4: Settings lives under the Profile tab's gear. Opens it and waits
    /// for Settings to appear.
    func openSettings(timeout: TimeInterval = 5) {
        ProfilePage(app: app).openSettings(timeout: timeout)
        XCTAssertTrue(
            createPackButton.waitForExistence(timeout: timeout),
            "SettingsPage: packs.createPack not found after opening Settings"
        )
    }

    // MARK: - Settings → sound authors (#267)

    var soundCreditsRow: XCUIElement { app.buttons["settings.soundCredits"] }
    var firstSoundAuthor: XCUIElement { app.buttons["soundCredits.author.0"] }
    var soundCreditsFailed: XCUIElement { app.staticTexts["soundCredits.failed"] }
    var soundCreditsRetry: XCUIElement { app.buttons["soundCredits.retry"] }

    /// The row is in About, at the end of a long list.
    func openSoundCredits() {
        var swipes = 0
        while !(soundCreditsRow.exists && soundCreditsRow.isHittable), swipes < 8 {
            app.scrollViews.firstMatch.swipeUp()
            swipes += 1
        }
        soundCreditsRow.waitAndTap()
    }

    // MARK: - Settings → order sheet

    var createPackButton: XCUIElement {
        app.buttons["packs.createPack"]
    }

    /// Tap "Create a pack" and wait for the order form step of the modal.
    func openCreatePack(timeout: TimeInterval = 10) {
        XCTAssertTrue(
            createPackButton.waitForExistence(timeout: timeout),
            "SettingsPage: packs.createPack button not found"
        )
        createPackButton.waitAndTap()
        XCTAssertTrue(
            promptField.waitForExistence(timeout: timeout),
            "SettingsPage: orderPack.prompt not found after opening Create Pack"
        )
    }

    // MARK: - Order sheet: form → summary → pay

    /// `TextField(axis: .vertical)` can surface as either a text field or a
    /// text view depending on the multiline backing store, so match by
    /// identifier across any element type rather than a specific query type.
    var promptField: XCUIElement {
        app.descendants(matching: .any)["orderPack.prompt"]
    }

    /// Form step primary CTA ("Continue" → payment summary).
    var submitButton: XCUIElement {
        app.buttons["orderPack.submit"]
    }

    /// Required difficulty choice on the form (#224); Continue stays disabled
    /// until one is picked.
    var mediumDifficultyButton: XCUIElement {
        app.buttons["orderPack.difficulty.medium"]
    }

    /// Summary step primary CTA ("Pay & create pack") — the point of no return.
    var payButton: XCUIElement {
        app.buttons["orderPack.pay"]
    }

    /// Type a topic, continue to the payment summary, and pay. #138 split the
    /// old single "Create pack" tap into these two steps, with the
    /// no-cancellation notice in between.
    func submitOrder(prompt: String = SettingsPage.validPrompt, timeout: TimeInterval = 5) {
        XCTAssertTrue(
            promptField.waitForExistence(timeout: timeout),
            "SettingsPage: orderPack.prompt not found"
        )
        // Pick the level first, while the keyboard is still down (#224).
        XCTAssertTrue(
            mediumDifficultyButton.waitForExistence(timeout: timeout),
            "SettingsPage: orderPack.difficulty.medium not found"
        )
        mediumDifficultyButton.waitAndTap()
        promptField.waitAndTap()
        promptField.typeText(prompt)
        XCTAssertTrue(
            submitButton.waitForExistence(timeout: timeout),
            "SettingsPage: orderPack.submit not found"
        )
        XCTAssertTrue(
            submitButton.isEnabled,
            "SettingsPage: orderPack.submit is disabled — the prompt did not validate"
        )
        submitButton.waitAndTap()

        XCTAssertTrue(
            payButton.waitForExistence(timeout: timeout),
            "SettingsPage: orderPack.pay not found — the payment summary did not appear"
        )
        payButton.waitAndTap()
    }

    // MARK: - Order sheet (delivered)

    var startQuizButton: XCUIElement {
        app.buttons["orderProgress.startQuiz"]
    }

    /// Wait for the delivered CTA (the `--ui-test` `MockPackOrderService`
    /// default fixture delivers on the first poll) and tap it. Identifier kept
    /// from the pushed OrderProgress screen so the RS assertions stay stable.
    func startQuizFromProgress(timeout: TimeInterval = 10) {
        XCTAssertTrue(
            startQuizButton.waitForExistence(timeout: timeout),
            "SettingsPage: orderProgress.startQuiz not found — order did not reach .delivered"
        )
        startQuizButton.waitAndTap()
    }
}
