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

    // MARK: RS-49a — This phone → Fast → Quietly → Home plays it

    // Regression guarded: the setup must stand before Home with nothing
    // picked, let nobody past a question without an answer, and hand its
    // picks to Home, whose "How you play" card then names them.
    @MainActor
    func testRS49aSetupPicksReachHome() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--app-config-multiplayer"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49a: no start setup at launch")
        XCTAssertFalse(app.buttons["home.startQuiz"].exists, "RS-49a: Home is reachable around the setup")

        setup.answer("who.this_phone", scenario: "RS-49a")
        setup.answer("pace.fast", scenario: "RS-49a")
        setup.answer("sound.quiet", scenario: "RS-49a")

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        // The card reads as one button: its title and the summary under it.
        let card = home.playStyleCard
        XCTAssertTrue(card.waitForExistence(timeout: 3), "RS-49a: no How you play card")
        XCTAssertTrue(card.label.contains("Fast · Quietly"), "RS-49a: Home does not play the picks: \(card.label)")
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
}
