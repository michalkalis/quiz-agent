//
//  RSDailyChallengeTests.swift
//  HangsUITests
//
//  RS-25 — the daily challenge click-through (#205). `--ui-test-daily-home`
//  turns the server switch on and plays a scripted five-question challenge
//  on the UI-test mocks (`DailyChallengeFixtures`), so no backend is involved.
//

import XCTest

final nonisolated class RSDailyChallengeTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = false
    }

    // MARK: RS-25 — Home card → five questions → daily round end → played card

    // Regression guarded: the daily challenge must play through the ordinary
    // quiz screens, show the crowd strip on an answered question's result card
    // (a skipped one shows no result, #260), end on its own
    // round end (Share icon, Next quiz + Home, never Play Again) and, back Home, the card
    // must show the day as played instead of offering it again.
    @MainActor
    func testRS25DailyChallengePlaysThroughToItsRoundEnd() {
        let app = RSFlow.launch(["--ui-test-daily-home"])
        let home = HomePage(app: app)
        home.assertVisible()

        XCTAssertTrue(home.dailyPlayButton.waitForExistence(timeout: 10), "RS-25: no daily challenge card on Home")
        home.dailyPlayButton.waitAndTap()

        let question = QuestionPage(app: app)
        let result = ResultPage(app: app)
        let crowd = app.descendants(matching: .any)["result.crowd"]
        for number in 1 ... 5 {
            // Wait for this question's own number: right after a skip or a
            // result the outgoing question can still be on screen (#264.2).
            question.waitForCounter("\(number)/5", scenario: "RS-25")
            if number == 2 || number == 3 {
                // #260: a skip goes straight on, no result card, no strip.
                question.skipAndWaitForNext(scenario: "RS-25")
                XCTAssertFalse(crowd.exists, "RS-25: question \(number) skip showed a crowd strip")
                continue
            }
            question.textInputToggle.waitAndTap()
            question.textField.waitAndTap()
            question.textField.typeText("odpoved")
            question.textSubmit.waitAndTap()
            result.waitForResult(timeout: 15)
            // The script: every answered question carries a strip.
            XCTAssertTrue(crowd.waitForExistence(timeout: 5), "RS-25: question \(number) result has no crowd strip")
            // The result moves on by itself (UI tests seed an 8 s auto-advance).
            // A tap on Next races that countdown on a slow runner (the button
            // is gone between the hittable check and the tap), so let it run.
            result.waitForDismissal(timeout: 20, scenario: "RS-25")
        }

        let end = DailyRoundEndPage(app: app)
        end.waitForScreen(scenario: "RS-25")
        XCTAssertTrue(end.tiles.exists, "RS-25: the round end has no tiles")
        XCTAssertTrue(end.shareButton.exists, "RS-25: the round end has no Share")
        XCTAssertTrue(end.nextQuizButton.exists, "RS-25: the round end offers no next quiz")
        XCTAssertFalse(app.buttons["completion.playAgain"].exists, "RS-25: a second attempt is offered")

        end.homeButton.waitAndTap()
        XCTAssertTrue(home.dailyOpenButton.waitForExistence(timeout: 10), "RS-25: back Home the day is not shown as played")
        XCTAssertFalse(home.dailyPlayButton.exists, "RS-25: a played day is offered again")
        RSFlow.assertAlive(app, "RS-25")
    }
}
