//
//  RSMCQTests.swift
//  HangsUITests
//
//  RS-09 and RS-10 from docs/testing/regression-scenarios.md, frozen into
//  XCUITest (#180 track D). Multiple choice: the voice path goes through the
//  confirmation sheet (#171 track I, #45 D4); the tap path submits directly.
//
import XCTest

final nonisolated class RSMCQTests: XCTestCase {
    private let client = UITestClient()

    override func setUp() {
        super.setUp()
        // true, not false: stopping at the first failure inside an `async` test
        // crashes the test runner, and a crashed test is never repeated (#264).
        continueAfterFailure = true
    }

    // MARK: RS-09 — MCQ voice answer goes through confirmation

    // Regression guarded: a spoken MCQ answer opens the confirmation sheet with
    // exactly what the server heard (#208.8: the backend transcribes and grades;
    // #185 track G — it places the answer among the options), the options stay
    // on screen, and nothing is graded until Confirm. One fresh launch per
    // variant: an option's text and a free answer.
    @MainActor
    func testRS09MCQVoiceAnswerGoesThroughConfirmation() async throws {
        try await runMCQVoicePass(transcript: "Jupiter")
        try await runMCQVoicePass(transcript: "something unrelated")
    }

    @MainActor
    private func runMCQVoicePass(transcript: String) async throws {
        let tag = "RS-09 (\(transcript))"
        // The 5 s speech-start window is parked for this scenario: it injects the
        // answer only after several queries, and on a slow runner the window
        // closed first and ended the recording empty (CI 2026-09-24).
        let app = RSFlow.launch(["--ui-test-mcq", "--ui-test-park-speech-window"])
        let question = RSFlow.startMCQQuiz(app)

        XCTAssertTrue(question.option("a").exists, "\(tag): mcq.option.a missing — MCQ screen not rendered")

        // The fixture's 1 s answer timer auto-starts recording; no Record tap here.
        question.waitForState("recording", timeout: 10)
        // #257.2: the hint bar ("say 1-4 or the answer") is gone; the pink
        // Listening button is the sign that the mic is open.
        XCTAssertTrue(
            question.stopButton.waitForExistence(timeout: 5),
            "\(tag): the Listening button (question.stop) is missing while the mic is open"
        )

        try await client.sendSpokenAnswer(transcript)

        let confirmation = ConfirmationPage(app: app)
        confirmation.waitForTranscript(timeout: 5, scenario: tag)
        // The a11y label carries a spoken prefix ("Your transcribed answer: …"),
        // so the prefill is matched as the label's tail.
        XCTAssertTrue(
            confirmation.answer.label.hasSuffix(transcript),
            "\(tag): sheet reads '\(confirmation.answer.label)', expected it to end with '\(transcript)'"
        )
        XCTAssertEqual(question.stateValue, "processing", "\(tag): nothing may be graded before Confirm")
        XCTAssertTrue(question.option("b").exists, "\(tag): options disappeared while the sheet is up")

        confirmation.confirmButton.waitAndTap()
        ResultPage(app: app).waitForResult(timeout: 10)
        RSFlow.assertAlive(app, tag)
    }

    // MARK: RS-10 — MCQ tap answer submits directly

    // Regression guarded: tapping an option is an explicit choice — it submits
    // straight to evaluation (processing → result) and does NOT open the
    // confirmation sheet the voice path uses. The mock grades instantly, so
    // `processing` is transient and the result screen is the observable.
    @MainActor
    func testRS10MCQTapAnswerSubmitsDirectly() async throws {
        let app = RSFlow.launch(["--ui-test-mcq"])
        // A new player starts on Timed (#257); a countdown that runs out on a
        // slow runner before the tap would skip past the result this scenario
        // waits for. The tap path is the same untimed or timed, so pin untimed.
        let home = HomePage(app: app)
        home.assertVisible()
        home.setTile("timed", on: false, scenario: "RS-10")
        let question = RSFlow.startMCQQuiz(app)

        XCTAssertTrue(question.option("b").waitForExistence(timeout: 10), "RS-10: mcq.option.b missing")
        question.option("b").waitAndTap()

        let result = ResultPage(app: app)
        result.waitForResult(timeout: 8)
        XCTAssertFalse(
            ConfirmationPage(app: app).isPresented,
            "RS-10: a tap on an option opened the confirmation sheet — taps must submit directly"
        )
        RSFlow.assertAlive(app, "RS-10")
    }
}
