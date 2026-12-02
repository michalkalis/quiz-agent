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
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--app-config-multiplayer"])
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
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--app-config-multiplayer"])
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
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--app-config-family"])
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
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--app-config-multiplayer"])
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

    // MARK: RS-49e — First launch: the setup is the onboarding, mic asked at "Audio mode: on"

    // Regression guarded (founder 2026-12-02): a new player sees the setup
    // first (never a second onboarding after it), the AI services disclosure
    // on its first question, "Next" at the bottom, and the microphone is
    // asked only when "Audio mode: on" is picked.
    @MainActor
    func testRS49eFirstLaunchIsTheSetup() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--app-config-multiplayer"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49e: no setup on the first launch")
        XCTAssertTrue(app.staticTexts["setup.aiDisclosure"].exists, "RS-49e: no AI services disclosure on the first question")
        XCTAssertFalse(setup.next.isEnabled, "RS-49e: Next on before an answer")
        setup.option("who.this_phone").tap()
        XCTAssertTrue(setup.option("pace.explained").waitForExistence(timeout: 3), "RS-49e: a tap did not move on")
        setup.option("pace.explained").tap()
        XCTAssertTrue(app.staticTexts["setup.micNote"].waitForExistence(timeout: 3), "RS-49e: no microphone note before asking")
        setup.option("sound.voice").tap()

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        XCTAssertFalse(app.descendants(matching: .any)["onboarding.permission"].exists, "RS-49e: the old onboarding followed the setup")
        XCTAssertTrue(home.playStyleCard.waitForExistence(timeout: 3), "RS-49e: no How you play card")
        XCTAssertTrue(home.playStyleCard.label.contains("Relaxed · Audio on"), "RS-49e: picks lost: \(home.playStyleCard.label)")
        RSFlow.assertAlive(app, "RS-49e")
    }

    // MARK: RS-49f — First launch, microphone refused: audio off, a way to Settings, Done

    // Regression guarded: a refused microphone is never a dead end; the setup
    // switches to audio off in place, says where to turn the mic on, and
    // "Done" lands on Home ready to play by typing.
    @MainActor
    func testRS49fMicRefusedStillPlays() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-first-run", "--ui-test-mic-refused"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49f: no setup on the first launch")
        setup.option("pace.fast").tap()
        XCTAssertTrue(setup.option("sound.voice").waitForExistence(timeout: 3), "RS-49f: no sound question")
        setup.option("sound.voice").tap()
        XCTAssertTrue(app.staticTexts["setup.micOff"].waitForExistence(timeout: 3), "RS-49f: no note after the refusal")
        XCTAssertTrue(app.buttons["setup.openSettings"].exists, "RS-49f: no way to Settings")
        XCTAssertTrue(setup.option("sound.quiet").isSelected, "RS-49f: audio did not switch off")
        setup.next.tap()

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        XCTAssertTrue(home.playStyleCard.label.contains("Timed · Audio off"), "RS-49f: \(home.playStyleCard.label)")
        RSFlow.assertAlive(app, "RS-49f")
    }

    // MARK: RS-49g — Second skip in a row: "Don't show this again?" → Yes → the Home switch is off

    // Regression guarded: the back-off asks natively, "Yes" ends it, and the
    // Home "How you play" switch is the way back.
    @MainActor
    func testRS49gNeverAgainTurnsTheSwitchOff() {
        let app = RSFlow.launch(["--ui-test-start-setup", "--ui-test-start-setup-skipped-once"])
        let setup = StartSetupPage(app: app)
        XCTAssertTrue(setup.root.waitForExistence(timeout: 10), "RS-49g: no setup at launch")
        XCTAssertTrue(setup.next.isEnabled, "RS-49g: a returning setup has its answers picked")
        Self.capture(app, "returning-step")
        setup.skip.tap()
        let alert = app.alerts.firstMatch
        XCTAssertTrue(alert.waitForExistence(timeout: 3), "RS-49g: no never-again question on the second skip")
        Self.capture(app, "never-again")
        alert.buttons["Yes"].firstMatch.tap() // a11y-id: system alert (UIAlertController drops identifiers)

        let home = HomePage(app: app)
        home.assertVisible(timeout: 5)
        home.openPlayStyle(scenario: "RS-49g")
        let toggle = app.switches["home.playStyle.startSetup"].firstMatch
        if !toggle.isHittable { app.swipeUp() }
        XCTAssertTrue(toggle.waitForExistence(timeout: 3), "RS-49g: no start setup switch")
        XCTAssertEqual(toggle.value as? String, "0", "RS-49g: the switch is still on after Yes")
        Self.capture(app, "home-switch")
        RSFlow.assertAlive(app, "RS-49g")
    }

    /// Preview pictures for the founder, only when a folder is given.
    @MainActor
    private static func capture(_: XCUIApplication, _ name: String) {
        guard let dir = ProcessInfo.processInfo.environment["PREVIEW_DIR"] else { return }
        let data = XCUIScreen.main.screenshot().pngRepresentation
        try? data.write(to: URL(fileURLWithPath: "\(dir)/\(name)-\(ProcessInfo.processInfo.environment["PREVIEW_TAG"] ?? "x").png"))
    }
}
