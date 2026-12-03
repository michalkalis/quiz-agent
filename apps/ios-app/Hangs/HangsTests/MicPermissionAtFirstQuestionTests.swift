//
//  MicPermissionAtFirstQuestionTests.swift
//  HangsTests
//
//  #188 G7: onboarding's "Maybe later" leaves microphone access undecided, so
//  the quiz start is where it gets asked (before any mic user). These pin the decision: ask
//  only while undetermined, never again once the user has decided.
//

@testable import Hangs
import Testing

@Suite("Microphone permission at the first question")
struct MicPermissionAtFirstQuestionTests {
    // WHY (#253, founder 2026-12-03): iOS's prompt must never come before the
    // app's own explanation; a player who skipped the setup sees why the app
    // wants the mic first, and only "Allow Microphone" lets iOS ask.
    @Test("undetermined: the explanation first, iOS asks once only after it is acknowledged")
    @MainActor
    func undeterminedExplainsThenAsksOnce() async throws {
        let (viewModel, mockAudio) = Fixtures.makeViewModelWithAudio()
        mockAudio.micPermissionStatus = .undetermined

        let start = Task { await viewModel.startNewQuiz(maxQuestions: 10) }
        await pumpUntil({ viewModel.showsMicrophoneExplanation }, "no explanation before the system prompt")
        #expect(mockAudio.micPermissionRequestCount == 0, "iOS asked before the explanation was acknowledged")
        #expect(viewModel.quizState == .startingQuiz)

        viewModel.acknowledgeMicrophoneExplanation()
        await start.value

        #expect(!viewModel.showsMicrophoneExplanation)
        #expect(mockAudio.micPermissionRequestCount == 1)
        #expect(viewModel.quizState == .askingQuestion)
    }

    // WHY: Home's Cancel must still leave a start held by the explanation:
    // the explanation closes, iOS never asks, Home is back.
    @Test("undetermined: cancelling the start closes the explanation without asking")
    @MainActor
    func cancelWhileExplaining() async throws {
        let (viewModel, mockAudio) = Fixtures.makeViewModelWithAudio()
        mockAudio.micPermissionStatus = .undetermined

        let start = viewModel.beginQuizStart(maxQuestions: 10)
        await pumpUntil({ viewModel.showsMicrophoneExplanation }, "no explanation")
        viewModel.cancelQuizStart()
        await start.value

        #expect(!viewModel.showsMicrophoneExplanation)
        #expect(mockAudio.micPermissionRequestCount == 0)
        #expect(viewModel.quizState == .idle)
    }

    @Test("granted: recording starts without asking")
    @MainActor
    func grantedDoesNotAsk() async throws {
        let (viewModel, mockAudio) = Fixtures.makeViewModelWithAudio()
        mockAudio.micPermissionStatus = .granted

        await viewModel.startNewQuiz(maxQuestions: 10)

        #expect(mockAudio.micPermissionRequestCount == 0)
        #expect(!viewModel.showsMicrophoneExplanation, "a decided mic needs no explanation")
    }

    @Test("denied: not asked again, the quiz carries on as it does today")
    @MainActor
    func deniedDoesNotAsk() async throws {
        let (viewModel, mockAudio) = Fixtures.makeViewModelWithAudio()
        mockAudio.micPermissionStatus = .denied

        await viewModel.startNewQuiz(maxQuestions: 10)

        #expect(mockAudio.micPermissionRequestCount == 0)
        #expect(viewModel.quizState == .askingQuestion)
    }
}
