//
//  AnalyticsFailureEventsTests.swift
//  HangsTests
//
//  Analytics audit batch 2: the failures a player sees. Each event must fire
//  in the failure situation with the properties that say where and what kind,
//  or the funnel stays blind to the moments players give up. (The join
//  failure lives in RoomViewModelTests, next to the join it observes.)
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Analytics: failures the player sees")
@MainActor
struct AnalyticsFailureEventsTests {
    private func makeVM(_ analytics: MockAnalyticsClient, network: MockNetworkService = Fixtures.makeFullMockNetwork()) -> QuizViewModel {
        QuizViewModel(
            networkService: network,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock()),
            analytics: analytics
        )
    }

    // MARK: - error_shown

    // WHY: quiz_abandoned says a round ended on an error screen, not which
    // failure it was; kind and step turn that into a cause.
    @Test("an error screen is error_shown with its step, kind and question", arguments: [
        (URLError(.notConnectedToInternet) as Error, ErrorShownKind.offline),
        (URLError(.timedOut), .timeout),
        (NetworkError.serverError(statusCode: 503, message: "x"), .server),
        (NetworkError.sessionNotFound, .sessionLost),
        (NetworkError.invalidResponse, .badResponse),
        (CancellationError(), .other),
    ] as [(Error, ErrorShownKind)])
    func errorShown(error: Error, kind: ErrorShownKind) {
        let analytics = MockAnalyticsClient()
        let vm = makeVM(analytics)
        vm.currentSession = Fixtures.session(answered: 2)
        vm.quizState = .processing

        vm.setError(message: "x", context: .submission, error: error)

        #expect(analytics.events(named: "error_shown") == [.errorShown(context: .submit, kind: kind, question: 3)])
    }

    // MARK: - read_aloud_failed

    // WHY: a voice-first app that goes silent is its worst failure; the
    // question read is retried once and only the final failure counts.
    @Test("a question read that fails twice is read_aloud_failed target question")
    func questionReadFailed() async {
        let analytics = MockAnalyticsClient()
        let network = Fixtures.makeFullMockNetwork()
        network.setNetworkCondition(.offline, for: [.downloadAudio])
        let vm = makeVM(analytics, network: network)
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.quizState = .askingQuestion

        await vm.audioDeviceState.playQuestionAudio(from: "https://example.com/q.mp3")

        #expect(analytics.events(named: "read_aloud_failed") == [.readAloudFailed(target: .question)])
    }

    @Test("an explanation or recap that cannot be fetched is read_aloud_failed; a played one is not", arguments: [
        (ReadAloudTarget.explanation, ReadAloudFailureTarget.explanation),
        (.recapSummary, .recap),
        (.recapEntry(2), .recap),
    ])
    func spokenReadFailed(target: ReadAloudTarget, expected: ReadAloudFailureTarget) {
        let analytics = MockAnalyticsClient()
        let vm = makeVM(analytics)

        vm.noteReadAloud(target, ReadAloudOutcome(played: true, failed: false))
        #expect(analytics.events(named: "read_aloud_failed").isEmpty)

        vm.noteReadAloud(target, ReadAloudOutcome(played: false, failed: true))
        #expect(analytics.events(named: "read_aloud_failed") == [.readAloudFailed(target: expected)])
    }

    // MARK: - paywall_products_missing

    // WHY: a paywall with no prices can never convert; the source tells which
    // door led there, apart from low conversion.
    @Test("missing products name the screen that opened the paywall")
    func paywallProductsMissing() {
        let analytics = MockAnalyticsClient()
        let vm = makeVM(analytics)

        vm.trackPaywallProductsMissing()
        #expect(analytics.events(named: "paywall_products_missing").isEmpty, "no paywall was shown, so no source to report")

        vm.presentPaywall(source: .settings)
        vm.trackPaywallProductsMissing()

        #expect(analytics.events(named: "paywall_products_missing") == [.paywallProductsMissing(source: .settings)])
    }
}
