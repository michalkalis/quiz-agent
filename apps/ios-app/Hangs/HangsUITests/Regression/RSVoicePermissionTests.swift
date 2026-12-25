//
//  RSVoicePermissionTests.swift
//  HangsUITests
//
//  RS-49 — a new player lands on Home (no start setup, #257.6) and Voice asks
//  for the microphone and speech recognition only when it is turned on, behind
//  the app's own explanation (#257.4). `--ui-test-first-run` = a fresh install
//  with nothing asked yet; `--ui-test-mic-refused` = iOS will say no.
//

import XCTest

final nonisolated class RSVoicePermissionTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-49a — first launch → Home → Voice → Not now → Voice → Continue → on

    // Regression guarded: a fresh install must stand on Home at once, with the
    // AI services note and voice off; turning Voice on explains first, "Not now"
    // leaves voice off with a line that says so, and a later "Continue" turns it on.
    @MainActor
    func testRS49aFirstLaunchVoiceExplainsThenTurnsOn() {
        let app = RSFlow.launch(["--ui-test-first-run"])
        let home = HomePage(app: app)
        let page = VoiceExplanationPage(app: app)
        home.assertVisible(timeout: 10)
        XCTAssertTrue(page.aiDisclosure.exists, "RS-49a: the AI services note is missing on a first launch")
        XCTAssertFalse(home.tileIsOn("voice"), "RS-49a: Voice is on in a fresh install")

        home.tile("voice").waitAndTap()
        XCTAssertTrue(page.root.waitForExistence(timeout: 5), "RS-49a: no explanation before the permissions")
        page.notNowButton.waitAndTap()
        XCTAssertTrue(page.notice.waitForExistence(timeout: 10), "RS-49a: Not now left no line under the tiles")
        XCTAssertFalse(home.tileIsOn("voice"), "RS-49a: Not now turned Voice on")
        XCTAssertFalse(page.openSettings.exists, "RS-49a: Settings offered though nothing was refused")

        home.tile("voice").waitAndTap()
        XCTAssertTrue(page.root.waitForExistence(timeout: 5), "RS-49a: the explanation did not come back")
        page.continueButton.waitAndTap()
        XCTAssertTrue(home.tile("voice").waitForExistence(timeout: 10))
        XCTAssertTrue(waitUntil { home.tileIsOn("voice") }, "RS-49a: Continue did not turn Voice on")
        XCTAssertFalse(page.notice.exists, "RS-49a: the old line stayed after Voice turned on")
        RSFlow.assertAlive(app, "RS-49a")
    }

    // MARK: RS-49b — iOS refuses → Voice stays off, Settings offered

    // Regression guarded: a system refusal must never leave a silent nothing:
    // voice stays off and the line offers iOS Settings (iOS asks only once).
    @MainActor
    func testRS49bRefusedMicrophoneOffersSettings() {
        let app = RSFlow.launch(["--ui-test-first-run", "--ui-test-mic-refused"])
        let home = HomePage(app: app)
        let page = VoiceExplanationPage(app: app)
        home.assertVisible(timeout: 10)

        home.tile("voice").waitAndTap()
        XCTAssertTrue(page.root.waitForExistence(timeout: 5), "RS-49b: no explanation before the permissions")
        page.continueButton.waitAndTap()
        XCTAssertTrue(page.openSettings.waitForExistence(timeout: 5), "RS-49b: a refusal offers no way to Settings")
        XCTAssertFalse(home.tileIsOn("voice"), "RS-49b: Voice turned on without the microphone")
        RSFlow.assertAlive(app, "RS-49b")
    }

    private func waitUntil(timeout: TimeInterval = 5, _ condition: () -> Bool) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if condition() { return true }
            RunLoop.current.run(until: Date().addingTimeInterval(0.1))
        }
        return condition()
    }
}
