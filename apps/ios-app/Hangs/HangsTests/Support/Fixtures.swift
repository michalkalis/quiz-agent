//
//  Fixtures.swift
//  HangsTests
//
//  Shared test fixtures and factory functions for QuizViewModelTests.
//  Eliminates duplicated makeViewModel helpers across test suites.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

// MARK: - Deterministic time

// #180 track A: every timer, backoff and deadline on the quiz path runs on the
// one `AnyClock<Duration>` injected through `QuizViewModel(clock:)` (and the
// pack view models' `clock:`). A test that owns time builds the model with
// `AnyClock(TestClock())` and DRIVES it — `await clock.advance(by:)` — instead
// of waiting; `AnyClock(ImmediateClock())` collapses every wait for tests that
// only need the outcome. Advancing to just before a boundary and asserting
// nothing fired, then past it, pins the SHIPPED schedule (#133 audit: a
// `waitUntil` racing a production sleep is the defect). Instants for a model's
// fields come from `vm.clock.now`, never from `Date()`.

/// Run the main executor until `predicate` holds, bounded by a number of
/// scheduler turns instead of a wall-clock deadline. Valid ONLY once every
/// production sleep on the path is injected away: the sole thing left to wait
/// for is task scheduling, so there is no duration to race.
@MainActor
func pumpUntil(
    _ predicate: @MainActor () -> Bool,
    turns: Int = 200,
    _ comment: Comment? = nil,
    sourceLocation: SourceLocation = #_sourceLocation
) async {
    for _ in 0 ..< turns {
        if predicate() { return }
        await Task.yield()
    }
    if predicate() { return }
    Issue.record(comment ?? "pumpUntil exhausted \(turns) scheduler turns", sourceLocation: sourceLocation)
}

/// Like `pumpUntil`, for a flow that crosses the advance's audio settle, which
/// stays on wall time by design (#180 track A): polls in short real sleeps.
@MainActor
func pumpUntilAdvanced(
    _ predicate: @MainActor () -> Bool,
    _ comment: Comment? = nil,
    sourceLocation: SourceLocation = #_sourceLocation
) async {
    let deadline = ContinuousClock.now.advanced(by: .seconds(20))
    while ContinuousClock.now < deadline, !predicate() {
        await Task.yield()
        try? await Task.sleep(for: .milliseconds(5))
    }
    if predicate() { return }
    Issue.record(comment ?? "the advance never finished", sourceLocation: sourceLocation)
}

/// #184: where a batch-path test used to assert `mockAudio.isRecording`, the
/// observable is now the answer capture armed on the (mock) shared mic engine.
extension QuizViewModel {
    var isAnswerCaptureActive: Bool {
        (silenceDetectionService as? MockSilenceDetectionService)?.isAnswerCaptureActive ?? false
    }

    var mockSilence: MockSilenceDetectionService? {
        silenceDetectionService as? MockSilenceDetectionService
    }
}

// MARK: - Fixtures

@MainActor
enum Fixtures {
    // MARK: - Model Factories

    /// Returns a `QuizSession` populated with a single participant.
    static func makeQuizSession(
        id: String = "test_session_123",
        phase: String = "asking",
        maxQuestions: Int = 10
    ) -> QuizSession {
        QuizSession(
            id: id,
            mode: "single",
            phase: phase,
            maxQuestions: maxQuestions,
            currentDifficulty: "medium",
            category: nil,
            language: "en",
            participants: [
                Participant(
                    id: "p1",
                    userId: nil,
                    displayName: "Player",
                    score: 0,
                    answeredCount: 0,
                    correctCount: 0,
                    lastAnswer: nil,
                    lastResult: nil,
                    isHost: true,
                    isReady: true,
                    joinedAt: Date()
                ),
            ],
            expiresAt: Date().addingTimeInterval(30 * 60),
            createdAt: Date()
        )
    }

    /// Returns a `QuizSession` whose single participant carries the requested
    /// totals — the shared way tests pin the derived `QuizViewModel.score`/
    /// `questionsAnswered` (#113 T7: both are computed over `currentSession`,
    /// so direct assignment no longer exists). Thin wrapper over the app-target
    /// `QuizSession.preview` factory previews use, so there is ONE implementation.
    static func session(
        score: Double = 0.0,
        answered: Int = 0,
        correct: Int = 0,
        maxQuestions: Int = 10,
        phase: String = "asking",
        askedCount: Int? = nil
    ) -> QuizSession {
        QuizSession.preview(
            score: score,
            answered: answered,
            correct: correct,
            maxQuestions: maxQuestions,
            phase: phase,
            askedCount: askedCount
        )
    }

    /// Returns a `QuizSession` with no participants (lightweight session for currentSession injection).
    static func makeActiveSession(
        id: String = "test_session_123",
        phase: String = "asking",
        maxQuestions: Int = 10,
        language: String = "en"
    ) -> QuizSession {
        QuizSession(
            id: id,
            mode: "single",
            phase: phase,
            maxQuestions: maxQuestions,
            currentDifficulty: "medium",
            category: nil,
            language: language,
            participants: [],
            expiresAt: Date().addingTimeInterval(30 * 60),
            createdAt: Date()
        )
    }

    /// Returns a `Question` with sensible defaults for testing.
    static func makeQuestion(
        id: String = "q_001",
        text: String = "What is 2+2?",
        source: String = "Test Source",
        correctAnswer _: String = "4",
        generatedBy: String? = nil,
        reviewBadge: String? = nil,
        translationLanguage: String? = nil,
        reviewNote: String? = nil
    ) -> Question {
        Question(
            id: id,
            question: text,
            type: .text,
            possibleAnswers: nil,
            difficulty: "medium",
            topic: "Test Topic",
            category: "test",
            sourceUrl: "https://example.com/\(id)",
            sourceExcerpt: source,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: generatedBy,
            reviewBadge: reviewBadge,
            translationLanguage: translationLanguage,
            reviewNote: reviewNote
        )
    }

    /// Returns `QuizSettings` with sensible defaults for testing.
    static func makeQuizSettings() -> QuizSettings {
        QuizSettings.default
    }

    // MARK: - Mock Network Factory

    /// Returns a `MockNetworkService` pre-seeded with a `QuizSession` and a
    /// happy-path `QuizResponse`. Customise via `configure` closure.
    static func makeFullMockNetwork(
        sessionId: String = "test_session_123",
        configure: (MockNetworkService) -> Void = { _ in }
    ) -> MockNetworkService {
        let mock = MockNetworkService()
        mock.mockSession = makeQuizSession(id: sessionId)
        mock.mockResponse = QuizResponse(
            success: true,
            message: "Input processed",
            session: makeQuizSession(id: sessionId, phase: "asking"),
            currentQuestion: makeQuestion(id: "q_002", text: "Next question?", source: "Next"),
            evaluation: Evaluation(
                userAnswer: "Test",
                result: .correct,
                points: 1.0,
                correctAnswer: "Expected Answer",
                questionId: "q_001",
                explanation: nil
            ),
            feedbackReceived: ["answer: correct"],
            audio: nil
        )
        configure(mock)
        return mock
    }

    // MARK: - ViewModel Factories

    /// Simple ViewModel with default fresh mocks — no session or question pre-seeded.
    static func makeViewModel(clock: AnyClock<Duration> = .continuous) -> QuizViewModel {
        QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: clock
        )
    }

    /// ViewModel wired to a network mock pre-seeded with a session and happy-path response.
    /// Pass `shouldFail: true` to make all network calls throw.
    /// Returns `(viewModel, mockNetwork)` so callers can assert on the network mock.
    static func makeViewModelWithNetwork(
        shouldFail: Bool = false,
        clock: AnyClock<Duration> = .continuous,
        configure: (MockNetworkService) -> Void = { _ in }
    ) -> (QuizViewModel, MockNetworkService) {
        let mockNetwork = makeFullMockNetwork(configure: { mock in
            mock.shouldFail = shouldFail
            configure(mock)
        })
        let viewModel = QuizViewModel(
            networkService: mockNetwork,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: clock
        )
        return (viewModel, mockNetwork)
    }

    /// ViewModel wired to an audio mock with optional recording-failure injection.
    /// Also seeds the network mock so network-dependent flows succeed.
    /// Returns `(viewModel, mockAudio)` so callers can assert on the audio mock.
    static func makeViewModelWithAudio(
        shouldFailRecording: Bool = false,
        clock: AnyClock<Duration> = .continuous,
        notificationCenter: NotificationCenter? = nil
    ) -> (QuizViewModel, MockAudioService) {
        let mockAudio = MockAudioService(notificationCenter: notificationCenter)
        mockAudio.shouldFailRecording = shouldFailRecording
        let mockNetwork = makeFullMockNetwork()
        let viewModel = QuizViewModel(
            networkService: mockNetwork,
            audioService: mockAudio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: clock
        )
        return (viewModel, mockAudio)
    }

    /// ViewModel wired to a persistence mock.
    /// Returns `(viewModel, mockStore)` so callers can assert on save counts / saved values.
    static func makeViewModelWithPersistence(
        clock: AnyClock<Duration> = .continuous
    ) -> (QuizViewModel, MockPersistenceStore) {
        let mockStore = MockPersistenceStore()
        let viewModel = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: mockStore,
            silenceDetectionService: MockSilenceDetectionService(),
            clock: clock
        )
        return (viewModel, mockStore)
    }

    /// ViewModel pre-configured for answer-timer tests:
    /// `currentQuestion` and `quizState = .askingQuestion` are set on the returned model.
    static func makeViewModelForTimerTests(clock: AnyClock<Duration> = .continuous) -> QuizViewModel {
        let viewModel = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: clock
        )
        viewModel.currentQuestion = makeQuestion(id: "q_001", source: "Test")
        viewModel.quizState = .askingQuestion
        return viewModel
    }
}
