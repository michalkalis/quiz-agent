//
//  RSSoundQuestionTests.swift
//  HangsUITests
//
//  RS-58 from docs/testing/regression-scenarios.md: a question about a sound
//  (#267): the clip on a tap, the credit on the result, and the way out when
//  the sound never loads.
//
import XCTest

final nonisolated class RSSoundQuestionTests: XCTestCase {
    override func setUp() {
        super.setUp()
        // true, not false: see RSQuickNoteTests (#264).
        continueAfterFailure = true
    }

    // MARK: RS-58 — The clip can be played again, and its author is named

    // Regression guarded: the clip's tap must leave the question open (it
    // shares the replay's path with the microphone and the countdown), and the
    // licence obliges us to show the author on the result.
    @MainActor
    func testRS58SoundPlaysAgainAndResultNamesAuthor() async throws {
        let app = RSFlow.launch(["--ui-test-sound-question"])
        let question = RSFlow.startQuiz(app)
        XCTAssertTrue(question.playSoundButton.waitForExistence(timeout: 5), "RS-58: no Play sound button on a sound question")
        question.playSoundButton.waitAndTap()
        question.waitForState("askingQuestion", timeout: 5)

        let confirmation = try await RSFlow.recordAndCommit(
            app, question: question, transcript: "Jaguar", client: UITestClient(), scenario: "RS-58"
        )
        confirmation.confirmButton.waitAndTap()
        let result = ResultPage(app: app)
        result.waitForResult(timeout: 15)
        XCTAssertTrue(result.soundCredit.waitForExistence(timeout: 5), "RS-58: the clip's author is not named")
        XCTAssertTrue(result.soundCredit.label.contains("About Zoos"), "RS-58: the credit reads '\(result.soundCredit.label)'")
        result.playSoundButton.waitAndTap()
        XCTAssertTrue(result.continueButton.exists, "RS-58: the clip on the result left the result screen")
        RSFlow.assertAlive(app, "RS-58")
    }

    // The question cannot be answered without its sound, so another one must
    // come by itself and say why.
    @MainActor
    func testRS58bSoundThatNeverLoadsBringsAnotherQuestion() async throws {
        let app = RSFlow.launch([
            "--ui-test-sound-question", "--ui-test-network", "offline", "--ui-test-network-calls", "downloadAudio",
        ])
        let home = HomePage(app: app)
        home.assertVisible()
        home.tapStartQuiz()
        let question = QuestionPage(app: app)
        XCTAssertTrue(question.soundReplacedNote.waitForExistence(timeout: 20), "RS-58b: no note after the sound failed")
        XCTAssertFalse(question.playSoundButton.exists, "RS-58b: the unplayable question is still on screen")
        question.waitForState("askingQuestion", timeout: 10)
        RSFlow.assertAlive(app, "RS-58b")
    }
}
