//
//  RSStartSetupTests.swift
//  HangsUITests
//
//  RS-49 — the start setup before Home (#253, founder 2026-11-29/30). Off in
//  every other scenario; `--ui-test-start-setup` turns it on, and the mock
//  store has never seen it, so it comes at launch.
//

import XCTest

final nonisolated class RSStartSetupTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-49a — Classic game → Timed → swipe back → Timed → Audio off → Home

    // Regression guarded: the setup must stand before Home with nothing
    // picked, move on by itself after each tap, let a swipe go back with the
    // earlier pick kept, and hand its picks to Home, whose "How you play"
    // card then names them.
    @MainActor
    func testRS49aSetupPicksReachHome() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--app-config-multiplayer"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49a: no start setup at launch")
        XCTAssertFalse(app.buttons["home.startQuiz"].exists, "RS-49a: Home is reachable around the setup")

        setup.answer("who.this_phone", scenario: "RS-49a")
        setup.answer("pace.fast", scenario: "RS-49a")
        let quiet = setup.option("sound.quiet")
        XCTAssertTrue(quiet.waitForExistence(timeout: 3), "RS-49a: a tap did not move on")
        // A swipe during the slide is lost; swipe once the page has landed.
        let fast = setup.option("pace.fast")
        XCTAssertTrue(setup.swipeBack(until: fast), "RS-49a: a swipe did not go back")
        XCTAssertTrue(fast.isSelected, "RS-49a: the earlier pick was lost going back")
        fast.tap()
        setup.answer("sound.quiet", scenario: "RS-49a")

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        // The card reads as one button: its title and the summary under it.
        let card = home.playStyleCard
        XCTAssertTrue(card.waitForExistence(timeout: 3), "RS-49a: no How you play card")
        XCTAssertTrue(card.label.contains("Timed · Audio off"), "RS-49a: Home does not play the picks: \(card.label)")
        RSFlow.assertAlive(app, "RS-49a")
    }

    // MARK: RS-49b — Multiplayer → the Together tab

    // Regression guarded: a game together has its own rules, so "Multiplayer"
    // ends the setup at once and opens the Together tab, ready to host.
    @MainActor
    func testRS49bMultiplayerOpensTogether() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--app-config-multiplayer"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49b: no start setup at launch")
        setup.answer("who.multiplayer", scenario: "RS-49b")

        XCTAssertTrue(app.buttons["room.host"].waitForExistence(timeout: 10), "RS-49b: Together did not open after Multiplayer")
        RSFlow.assertAlive(app, "RS-49b")
    }

    // MARK: RS-49c — With kids → age → swipe back → sound → Home with kids

    // Regression guarded: "With kids" asks the kids' age as its own step
    // (founder 2026-12-01), a swipe goes back to it with the age kept, and
    // Home opens in the family version without asking the age again.
    @MainActor
    func testRS49cKidsAskTheAge() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--app-config-family"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49c: no start setup at launch")
        setup.answer("who.kids", scenario: "RS-49c")
        setup.answer("age.kids_7_9", scenario: "RS-49c")
        XCTAssertTrue(setup.option("sound.voice").waitForExistence(timeout: 3), "RS-49c: the age did not move on")
        let age = setup.option("age.kids_7_9")
        XCTAssertTrue(setup.swipeBack(until: age), "RS-49c: a swipe did not go back to the age")
        XCTAssertTrue(age.isSelected, "RS-49c: the age was lost going back")
        age.tap()
        setup.answer("sound.quiet", scenario: "RS-49c")

        let home = HomePage(app: app)
        XCTAssertTrue(home.startFamilyButton.waitForExistence(timeout: 10), "RS-49c: Home is not in the family version")
        XCTAssertFalse(home.familyBand("kids_7_9").exists, "RS-49c: Home asked the age again")
        RSFlow.assertAlive(app, "RS-49c")
    }

    // MARK: RS-49d — Classic game → Skip on the pace → Home with the defaults

    // Regression guarded: the founder (2026-12-02) wants the setup skippable
    // so it never annoys. "Skip" works after an answer too, lands on Home,
    // and the answer given before it does not change how the app plays: Home
    // keeps the app's own settings (Relaxed, audio on).
    @MainActor
    func testRS49dSkipLandsOnHomeWithDefaults() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--app-config-multiplayer"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49d: no start setup at launch")
        XCTAssertTrue(setup.skip.waitForExistence(timeout: 3), "RS-49d: no Skip on the first question")
        setup.answer("who.this_phone", scenario: "RS-49d")
        XCTAssertTrue(setup.option("pace.fast").waitForExistence(timeout: 3), "RS-49d: a tap did not move on")
        XCTAssertTrue(setup.skip.isHittable, "RS-49d: no Skip on the second question")
        setup.skip.tap()

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        XCTAssertFalse(setup.root.exists, "RS-49d: the setup stayed after Skip")
        let card = home.playStyleCard
        XCTAssertTrue(card.waitForExistence(timeout: 3), "RS-49d: no How you play card")
        XCTAssertTrue(card.label.contains("Relaxed · Audio on"), "RS-49d: Skip changed the settings: \(card.label)")
        RSFlow.assertAlive(app, "RS-49d")
    }
}
