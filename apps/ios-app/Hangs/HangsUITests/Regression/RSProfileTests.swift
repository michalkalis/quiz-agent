//
//  RSProfileTests.swift
//  HangsUITests
//
//  RS-30 — the Profile from Home, no tab bar (#213.4). RS-31 — the recap story
//  (#213.5). Cards and recaps come from the mock graph
//  (`UITestSupport.makeMockPlayerStats`), no backend.
//

import XCTest

final nonisolated class RSProfileTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-30 — Profile from Home: plan, All stats, Settings under the gear; no tab bar

    // Regression guarded: Settings opens from the gear on Home (TestFlight
    // build 90 feedback: Home had no way in) and from the Profile's; #216.3 moved the plan here and the stat cards
    // behind "All stats" (open and locked ones, without the retired cards);
    // and the app has no tab bar, on Home or in a quiz (founder 2026-12-10).
    @MainActor
    func testRS30ProfileFromHomeAndNoTabBar() {
        let app = RSFlow.launch()
        let profile = ProfilePage(app: app)

        let home = HomePage(app: app)
        XCTAssertTrue(home.settingsButton.waitForExistence(timeout: 5), "RS-30: Home has no settings gear")
        home.settingsButton.waitAndTap()
        XCTAssertTrue(
            app.descendants(matching: .any)["settings.voiceCommands"].waitForExistence(timeout: 5),
            "RS-30: Settings did not open from the Home gear"
        )
        profile.backButton.waitAndTap()
        XCTAssertTrue(home.startQuizButton.waitForExistence(timeout: 5), "RS-30: did not return to Home")
        XCTAssertFalse(profile.planLabel.exists, "RS-30: the plan is still on Home")
        profile.open()
        XCTAssertTrue(profile.planLabel.waitForExistence(timeout: 5), "RS-30: the plan is missing on the Profile")
        XCTAssertFalse(app.buttons["profile.myPacks"].exists, "RS-30: My packs is still on the Profile")

        profile.allStatsButton.waitAndTap()
        XCTAssertTrue(profile.card("totals").waitForExistence(timeout: 5), "RS-30: totals card missing in All stats")
        XCTAssertFalse(profile.card("hard_questions").exists, "RS-30: a retired card is still shown")
        profile.backButton.waitAndTap()

        XCTAssertTrue(profile.settingsButton.waitForExistence(timeout: 5), "RS-30: did not return to the Profile")
        profile.settingsButton.waitAndTap()
        XCTAssertTrue(
            app.descendants(matching: .any)["settings.voiceCommands"].waitForExistence(timeout: 5),
            "RS-30: Settings did not open from the Profile gear"
        )

        XCTAssertFalse(app.tabBars.firstMatch.exists, "RS-30: a tab bar is on screen")
        profile.backButton.waitAndTap() // Settings -> Profile
        profile.backButton.waitAndTap() // Profile -> Home
        XCTAssertTrue(home.startQuizButton.waitForExistence(timeout: 5), "RS-30: back from the Profile did not reach Home")
        let question = RSFlow.startQuiz(app)
        question.waitForState("askingQuestion", timeout: 10)
        XCTAssertFalse(app.tabBars.firstMatch.exists, "RS-30: a tab bar is on screen during a quiz")
        RSFlow.assertAlive(app, "RS-30")
    }

    // MARK: RS-31 — the recap card shows on the Profile with Share

    // Regression guarded: the recap is the reason to come back each month;
    // #216.3 made it one card on the Profile, and Share must be there (the
    // picture renders).
    @MainActor
    func testRS31RecapCardHasShare() {
        let app = RSFlow.launch()
        let profile = ProfilePage(app: app)

        profile.open()
        XCTAssertTrue(profile.recapCard.waitForExistence(timeout: 5), "RS-31: recap card missing")
        XCTAssertTrue(profile.recapShare.waitForExistence(timeout: 5), "RS-31: Share missing on the recap card")
        XCTAssertTrue(profile.recapShare.waitUntilHittable(), "RS-31: Share is on the recap card but cannot be tapped")
        RSFlow.assertAlive(app, "RS-31")
    }
}
