//
//  DailyRoundEndQuestionsTests.swift
//  HangsTests
//
//  #251 (founder, TF 1.3 b94, 2026-11-27): "po dohraní dennej výzvy by som
//  chcel vidieť aj zoznam otázok s odpoveďami, aby som si pozrel, čo som
//  dobre a čo zle odpovedal."
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#251 the daily round end lists the questions")
@MainActor
struct DailyRoundEndQuestionsTests {
    private let day = DailyChallengeDay(year: 2026, month: 10, day: 15)

    private typealias Round = (question: String, said: String, answer: String, right: Bool)

    /// The answers go in through the real capture path (`handleQuizResponse`),
    /// as in a played round (`recapEntries` is `private(set)`).
    private func makeView(rounds: [Round]) async -> DailyRoundEndView {
        let state = DailyChallengeFixtures.playedState(date: day.isoDate, language: "sk", marks: [true, false])
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.settings.answerRevealMode = .endOfSet
        vm.currentSession = Fixtures.makeQuizSession()
        for (index, round) in rounds.enumerated() {
            let id = "q_\(index + 1)"
            vm.currentQuestion = Fixtures.makeQuestion(id: id, text: round.question)
            vm.quizState = .processing
            await vm.handleQuizResponse(QuizResponse(
                success: true,
                message: "ok",
                session: Fixtures.makeQuizSession(),
                currentQuestion: Fixtures.makeQuestion(id: "q_next"),
                evaluation: Evaluation(
                    userAnswer: round.said, result: round.right ? .correct : .incorrect, points: round.right ? 1 : 0,
                    correctAnswer: round.answer, questionId: id, explanation: nil
                ),
                feedbackReceived: [],
                audio: nil
            ))
            vm.taskBag.cancel(.deferredAdvance)
        }
        #expect(vm.recapEntries.count == rounds.count)
        vm.activeDaily = DailyRound(day: day, language: "sk", state: state)
        vm.quizState = .finished
        vm.taskBag.cancelAll()
        let network = MockNetworkService()
        network.stubbedDailyState = state
        return DailyRoundEndView(viewModel: vm, daily: DailyChallengeViewModel(network: network, day: day, state: state))
    }

    /// WHY: the tiles say how many were right, not which. The player looks
    /// back at each question and the right answer, the one they missed too.
    @Test("each question shows with its right answer, a missed one included")
    func listsEveryQuestion() async throws {
        let view = await makeView(rounds: [
            ("Hlavné mesto Kanady?", "Ottawa", "Ottawa", true),
            ("Najdlhšia rieka Afriky?", "Kongo", "Níl", false),
        ])
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.questions") }
            let shown = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
            for text in ["Hlavné mesto Kanady?", "Ottawa", "Najdlhšia rieka Afriky?", "Níl"] {
                #expect(shown.contains(text), "\(text) missing from \(shown)")
            }
        }
    }

    /// WHY: a challenge played on another phone (or before this launch) has
    /// no answers here; an empty card would look broken.
    @Test("no list without this phone's answers")
    func noListWithoutAnswers() async throws {
        let view = await makeView(rounds: [])
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "daily.questions") }
        }
    }

    // MARK: - Reopened later (#251, founder TF 2026-12-01: questions and explanations still missing)

    private static let reviews = [
        DailyQuestionReview(questionId: "daily_q1", question: "Hlavné mesto Kanady?", answer: "Ottawa",
                            explanation: "Ottawa je hlavné mesto od roku 1857.", sourceUrl: nil, knew: true),
        DailyQuestionReview(questionId: "daily_q2", question: "Najdlhšia rieka Afriky?", answer: "Níl",
                            explanation: nil, sourceUrl: nil, knew: false),
    ]

    private func playedState(questions: [DailyQuestionReview]?) -> DailyChallengeState {
        let base = DailyChallengeFixtures.playedState(date: day.isoDate, language: "sk", marks: [true, false])
        let summary = base.summary!
        return DailyChallengeState(
            date: base.date, language: base.language, status: .played, total: base.total,
            summary: DailySummary(score: summary.score, total: summary.total, marks: summary.marks,
                                  players: summary.players, comparison: summary.comparison,
                                  rank: summary.rank, bestHit: summary.bestHit, questions: questions)
        )
    }

    private var inProgress: DailyChallengeState {
        DailyChallengeState(date: day.isoDate, language: "sk", status: .inProgress, total: 5, summary: nil)
    }

    /// A finished challenge opened from Home: no round in memory (restart, later in the day).
    private func reopened(daily: DailyChallengeViewModel) -> DailyRoundEndView {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.activeDaily = DailyRound(day: day, language: "sk", state: daily.state)
        vm.quizState = .finished
        vm.taskBag.cancelAll()
        #expect(vm.recapEntries.isEmpty)
        return DailyRoundEndView(viewModel: vm, daily: daily)
    }

    /// WHY: the daily set is the same five questions for everyone; players come
    /// back to the screen later in the day and expect to re-read what was asked
    /// and the right answer, without this phone's round in memory.
    @Test("reopened later, the list comes from the server's played state")
    func reopenedShowsServerList() async throws {
        let daily = DailyChallengeViewModel(network: MockNetworkService(), day: day, state: playedState(questions: Self.reviews))
        let view = reopened(daily: daily)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.questions") }
            let shown = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
            for text in ["Hlavné mesto Kanady?", "Ottawa", "Najdlhšia rieka Afriky?", "Níl"] {
                #expect(shown.contains(text), "\(text) missing from \(shown)")
            }
        }
    }

    /// WHY: the list rides on the state fetch. While it hangs the player still
    /// sees the score and can leave; once it answers the list appears.
    @Test("a held state fetch keeps score and exit, then the list arrives")
    func heldFetchThenList() async throws {
        let network = MockNetworkService()
        network.stubbedDailyState = playedState(questions: Self.reviews)
        let hold = network.hold(.fetchDailyChallenge)
        let daily = DailyChallengeViewModel(network: network, day: day, state: inProgress)
        let load = Task { await daily.loadIfMissing(day: day, language: "sk") }
        let view = reopened(daily: daily)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.score") }
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.close") }
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "daily.questions") }
        }
        hold.release()
        await load.value
        #expect(daily.state?.summary?.questions == Self.reviews)
        let after = reopened(daily: daily)
        try await ViewHosting.host(after) {
            #expect(throws: Never.self) { try after.inspect().find(viewWithAccessibilityIdentifier: "daily.questions") }
        }
    }

    /// WHY: a failed fetch (or an older server without the list) must not
    /// strand the player: score and exit stay, and no empty card shows.
    @Test("a failed state fetch keeps score and exit, no empty list")
    func failedFetchKeepsExit() async throws {
        let network = MockNetworkService()
        network.setNetworkCondition(.offline, for: [.fetchDailyChallenge])
        let daily = DailyChallengeViewModel(network: network, day: day, state: inProgress)
        await daily.loadIfMissing(day: day, language: "sk")
        #expect(daily.loadFailed)
        let view = reopened(daily: daily)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.score") }
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "daily.home") }
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "daily.questions") }
        }
    }

    /// WHY: live builds meet both servers: the new list and an older one without it.
    @Test("summary decodes with and without questions")
    func decodesQuestions() throws {
        let old = try JSONDecoder().decode(
            DailySummary.self, from: Data(#"{"score":1,"total":5,"marks":[true],"players":1}"#.utf8)
        )
        #expect(old.questions == nil)
        let json = #"{"score":1,"total":5,"marks":[true],"players":1,"questions":[{"question_id":"q","question":"Q?","answer":"A","explanation":"E","source_url":"https://x.org","knew":true}]}"#
        let new = try JSONDecoder().decode(DailySummary.self, from: Data(json.utf8))
        #expect(new.questions?.first?.sourceUrl == "https://x.org")
        #expect(new.questions?.first?.knew == true)
    }
}
