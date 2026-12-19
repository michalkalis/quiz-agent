//
//  StoreScreenshotCaptureTests.swift
//  HangsUITests
//
//  App Store raw captures (#265 — version 1.4 to the App Store). Not a regression
//  scenario: it only runs when STORE_SHOT_DIR is set (TEST_RUNNER_STORE_SHOT_DIR on
//  xcodebuild) and writes <dir>/<lang>/<scene>-light.png for scripts/store_screenshots/render.py.
//  The app runs in `--store-screenshots` mode (hand-written listing content, no
//  tester surface); STORE_SHOT_LANG = sk | cs | en picks the language.
//

import XCTest

final nonisolated class StoreScreenshotCaptureTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    private var outDir: String? { ProcessInfo.processInfo.environment["STORE_SHOT_DIR"] }
    private var lang: String { ProcessInfo.processInfo.environment["STORE_SHOT_LANG"] ?? "en" }

    @MainActor
    private func launch(_ extra: [String]) throws -> XCUIApplication {
        try XCTSkipIf(outDir == nil, "store captures run only with STORE_SHOT_DIR")
        let locale = ["sk": "sk_SK", "cs": "cs_CZ", "en": "en_US"][lang] ?? "en_US"
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launchArguments = [
            "--ui-test", "--store-screenshots", "-quizLanguage", lang,
            "-AppleLanguages", "(\(lang))", "-AppleLocale", locale,
        ] + extra
        app.launch()
        return app
    }

    @MainActor
    private func shoot(_ scene: String, settle: TimeInterval = 2.5) throws {
        RunLoop.current.run(until: Date().addingTimeInterval(settle))
        let dir = URL(fileURLWithPath: outDir!).appendingPathComponent(lang)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let png = XCUIScreen.main.screenshot().pngRepresentation
        try png.write(to: dir.appendingPathComponent("\(scene)-light.png"))
    }

    @MainActor
    private func scene(_ name: String, wait id: String) throws {
        let app = try launch(["--store-scene", name])
        XCTAssertTrue(app.descendants(matching: .any)[id].waitForExistence(timeout: 20), "\(name): \(id) missing")
        try shoot(name)
    }

    @MainActor func testResult() throws { try scene("result", wait: "result.continue") }
    @MainActor func testListening() throws { try scene("listening", wait: "question.text") }

    @MainActor func testHome() throws {
        let app = try launch(["--app-config-multiplayer"])
        XCTAssertTrue(HomePage(app: app).startQuizButton.waitForExistence(timeout: 20))
        XCTAssertTrue(RoomPage(app: app).togetherButton.waitForExistence(timeout: 10))
        try shoot("home")
    }

    @MainActor func testTogether() throws {
        let app = try launch(["--app-config-multiplayer", "--ui-test-room-full"])
        let room = RoomPage(app: app)
        room.togetherButton.waitAndTap()
        room.hostButton.waitAndTap()
        if room.nameField.waitForExistence(timeout: 5) {
            room.nameField.tap()
            room.nameField.typeText("Alex")
            room.nameSave.waitAndTap()
        }
        XCTAssertTrue(room.qrCode.waitForExistence(timeout: 15))
        try shoot("together")
    }

    @MainActor func testPack() throws {
        let app = try launch([])
        let home = HomePage(app: app)
        home.assertVisible(timeout: 20)
        home.revealCreatePack().waitAndTap()
        let settings = SettingsPage(app: app)
        XCTAssertTrue(app.descendants(matching: .any)["orderPack.prompt"].waitForExistence(timeout: 10))
        app.buttons["orderPack.difficulty.medium"].waitAndTap()
        let audience = "kids_7_9"
        app.buttons["orderPack.audience.\(audience)"].waitAndTap()
        app.buttons["orderPack.submit"].waitAndTap()
        XCTAssertTrue(app.buttons["orderPack.pay"].waitForExistence(timeout: 10))
        _ = settings
        try shoot("pack")
    }
}
