//
//  RSPackTests.swift
//  HangsUITests
//
//  RS-24 — a custom pack remembers what this phone played (#200, founder TF
//  test 2026-10-12). The played-through state is seeded by a DEBUG launch
//  argument; the pack list and the quiz run on the UI-test mocks.
//

import XCTest

final nonisolated class RSPackTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-24 — A played-through pack asks before it starts over

    // Regression guarded: finishing a pack used to end in a raw server error
    // on the next start. The card must say how far the pack was played, the
    // start must ask first (nothing starts behind the alert), and "Start over"
    // must play the pack again.
    @MainActor
    func testRS24PlayedThroughPackAsksBeforeStartingOver() {
        let app = RSFlow.launch(["--ui-test-pack-played-through"])
        let home = HomePage(app: app)
        home.assertVisible()

        XCTAssertTrue(home.packProgress.waitForExistence(timeout: 10), "RS-24: the pack card shows no played count")
        // Home grew (deck, quick-game row): on a phone the pack card can sit
        // under the Start bar, and a tap there starts a plain quiz instead.
        // Scroll until the whole card is above the bar, as a player would.
        var swipes = 0
        while home.packPlayButton.frame.maxY > home.startQuizButton.frame.minY - 8, swipes < 6 {
            app.scrollViews.firstMatch.swipeUp()
            swipes += 1
        }
        home.packPlayButton.waitAndTap()

        let alert = app.alerts.firstMatch
        XCTAssertTrue(alert.waitForExistence(timeout: 5), "RS-24: no start-over question for a played-through pack")
        let question = QuestionPage(app: app)
        XCTAssertFalse(question.questionText.exists, "RS-24: the quiz started behind the alert")

        alert.buttons["Start over"].waitAndTap() // a11y-id: system alert
        question.waitForQuestion(timeout: 15)
        RSFlow.assertAlive(app, "RS-24")
    }

    // MARK: RS-60 — "Start" said on a pack screen plays that pack (#117)

    // Regression guarded: on the finished order and in My packs the word did
    // nothing (before #257.5 it started an ordinary quiz). The mock opens a
    // pack's quiz with its own question, so an ordinary quiz fails here.
    @MainActor
    func testRS60aStartOnTheFinishedOrderPlaysThatPack() async throws {
        let app = RSFlow.launch(["--ui-test-commands-ready"])
        let settings = SettingsPage(app: app)
        settings.openSettings()
        settings.openCreatePack()
        settings.submitOrder()
        XCTAssertTrue(settings.startQuizButton.waitForExistence(timeout: 10), "RS-60a: the order never got ready")

        try await sayStart()
        assertPackQuiz(app, "RS-60a")
        XCTAssertFalse(settings.startQuizButton.exists, "RS-60a: the order sheet still covers the quiz")
    }

    @MainActor
    func testRS60bStartInMyPacksPlaysTheOnlyPack() async throws {
        let app = RSFlow.launch(["--ui-test-commands-ready"])
        let home = HomePage(app: app)
        home.assertVisible()
        let start = home.openMyPacks()
        XCTAssertTrue(start.waitForExistence(timeout: 10), "RS-60b: My packs shows no Start quiz")

        try await sayStart()
        assertPackQuiz(app, "RS-60b")
    }

    /// The button lives a moment after it appears; the word is said again
    /// until then, as a player would. A quiz under way ignores it.
    @MainActor
    private func sayStart() async throws {
        let client = UITestClient()
        for _ in 0 ..< 3 {
            try await client.sendCommand("start")
            try await Task.sleep(for: .milliseconds(700))
        }
    }

    @MainActor
    private func assertPackQuiz(_ app: XCUIApplication, _ scenario: String) {
        let question = QuestionPage(app: app)
        question.waitForQuestion(timeout: 15)
        XCTAssertTrue(
            question.questionText.label.contains("sulfuric acid"),
            "\(scenario): 'start' opened an ordinary quiz: \(question.questionText.label)"
        )
        RSFlow.assertAlive(app, scenario)
    }
}
