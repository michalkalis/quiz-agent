//
//  RSQuestionReportTests.swift
//  HangsUITests
//
//  RS-53 from docs/testing/regression-scenarios.md (#255 — players can
//  report a problem with a question): the ⋯ menu's "Report question" row
//  opens the sheet, Send goes out with no reason ticked (founder 2026-12-03:
//  a bare report just flags the question) and the thank-you appears, from
//  the question screen and from the result screen; Cancel leaves the quiz
//  as it was. What the report carries is pinned by the unit tests
//  (`QuestionReportViewModelTests`, `QuestionReportOutboxTests`).
//

import XCTest

final nonisolated class RSQuestionReportTests: XCTestCase {
    private let client = UITestClient()

    override func setUp() {
        super.setUp()
        // true, not false: stopping at the first failure inside an `async` test
        // crashes the test runner, and a crashed test is never repeated (#264).
        continueAfterFailure = true
    }

    // MARK: RS-53a — Report from the question screen with no reason

    // Regression guarded (founder 2026-12-03): Send was off until a reason
    // was ticked; a player who only wants to flag the question must be able
    // to send at once, and the quiz stays on the same question.
    @MainActor
    func testRS53aReportFromQuestionWithoutReason() async throws {
        let app = RSFlow.launch(["--ui-test-report-notice-stays"])
        let question = RSFlow.startQuiz(app)
        let questionText = question.questionText.label
        let report = QuestionReportPage(app: app)

        report.open(scenario: "RS-53a")
        XCTAssertFalse(report.reason("wrong_fact").isSelected, "RS-53a: a reason was ticked before the player tapped one")
        XCTAssertTrue(report.sendButton.isEnabled, "RS-53a: Send is off with no reason ticked")
        report.sendButton.waitAndTap()

        // The thank-you shows at once and fades after 2.5 s: look for it first.
        XCTAssertTrue(report.notice.waitForExistence(timeout: 10), "RS-53a: no thank-you after Send")
        report.waitForSheetToClose(scenario: "RS-53a")
        XCTAssertEqual(question.questionText.label, questionText, "RS-53a: reporting moved the quiz to another question")
        RSFlow.assertNoErrorBanner(question, "RS-53a")
        RSFlow.assertAlive(app, "RS-53a")
    }

    // MARK: RS-53b — Report from the result screen with no reason

    // Regression guarded (#255): the result screen offers the same row, and
    // the sheet holds the result. The spoken verdict's download is held (as
    // in RS-16) so the result's auto-advance cannot start before the menu
    // tap; the hold is released with the sheet open, so the verdict plays
    // while the report sheet holds the result.
    @MainActor
    func testRS53bReportFromResultWithoutReason() async throws {
        let app = RSFlow.launch(["--ui-test-report-notice-stays"])
        let question = RSFlow.startQuiz(app)
        let confirmation = try await RSFlow.recordAndCommit(
            app, question: question, transcript: "Paris", client: client, scenario: "RS-53b"
        )
        try await client.holdNetwork(["downloadAudio"])
        confirmation.confirmButton.waitAndTap()
        let result = ResultPage(app: app)
        result.waitForResult(timeout: 15)
        let verdict = result.verdict.label
        let report = QuestionReportPage(app: app)

        report.open(scenario: "RS-53b")
        try await client.releaseNetwork()
        XCTAssertTrue(report.sendButton.isEnabled, "RS-53b: Send is off with no reason ticked")
        report.sendButton.waitAndTap()

        // The thank-you shows at once and fades after 2.5 s: look for it first.
        XCTAssertTrue(report.notice.waitForExistence(timeout: 10), "RS-53b: no thank-you after Send")
        report.waitForSheetToClose(scenario: "RS-53b")
        XCTAssertTrue(result.continueButton.exists, "RS-53b: reporting left the result screen")
        XCTAssertEqual(result.verdict.label, verdict, "RS-53b: the verdict changed while the report was sent")
        RSFlow.assertAlive(app, "RS-53b")
    }

    // MARK: RS-53c — Cancel leaves the quiz untouched

    // Regression guarded (#255): closing the sheet without sending sends
    // nothing, shows no thank-you, and the quiz goes on from the same
    // question.
    @MainActor
    func testRS53cCancelLeavesQuizUntouched() async throws {
        let app = RSFlow.launch()
        let question = RSFlow.startQuiz(app)
        let questionText = question.questionText.label
        let counter = question.counter.exists ? question.counter.label : ""
        let report = QuestionReportPage(app: app)

        report.open(scenario: "RS-53c")
        report.reason("unclear").waitAndTap()
        report.cancelButton.waitAndTap()

        report.waitForSheetToClose(scenario: "RS-53c")
        XCTAssertFalse(report.notice.waitForExistence(timeout: 2), "RS-53c: a thank-you after Cancel — the report went out")
        XCTAssertEqual(question.questionText.label, questionText, "RS-53c: Cancel moved the quiz to another question")
        if !counter.isEmpty {
            XCTAssertEqual(question.counter.label, counter, "RS-53c: Cancel moved the question counter")
        }
        question.waitForState(in: ["askingQuestion", "recording"], timeout: 5)
        RSFlow.assertNoErrorBanner(question, "RS-53c")
        RSFlow.assertAlive(app, "RS-53c")
    }
}
