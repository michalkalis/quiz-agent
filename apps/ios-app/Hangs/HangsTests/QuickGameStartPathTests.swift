//
//  QuickGameStartPathTests.swift
//  HangsTests
//
//  #253 — start setup and quick game timing. Founder on TestFlight (build
//  from 8962e635): "quick quiz and no voice selected, and in the quiz there
//  is no countdown and there is a pause option" — seen in the daily
//  challenge. Founder 2026-12-01: the daily challenge follows the quick game
//  (countdown, moves on, no pause); a round with kids stays as it is. The
//  deadline tests set the question state by hand; these go the player's way:
//  the start setup's picks, a real quiz start whose question comes with its
//  read-aloud clip, and the question on screen.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("#253 quick game: the countdown and no pause after a real start")
@MainActor
struct QuickGameStartPathTests {
    private static let day = DailyChallengeDay(year: 2026, month: 12, day: 1)

    private func start(
        pace: StartSetupFlow.Pace = .fast,
        sound: StartSetupFlow.Sound,
        question: Question,
        daily: Bool = false
    ) async -> (QuizViewModel, MockNetworkService, TestClock<Duration>) {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork { mock in
            // The server hands the question over with its clip, as in production.
            mock.mockResponse = QuizResponse(
                success: true,
                message: "",
                session: Fixtures.makeQuizSession(),
                currentQuestion: question,
                evaluation: nil,
                feedbackReceived: [],
                audio: AudioInfo(feedbackUrl: nil, feedbackAudioBase64: nil, questionUrl: "https://example.com/q.mp3", format: "opus")
            )
        }
        network.networkClock = AnyClock(clock)
        network.mockAudioData = Data("opus-bytes".utf8)
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock),
            analytics: MockAnalyticsClient()
        )
        vm.recordingCoordinator.speechStartWindow = 60
        vm.recordingCoordinator.deadAirCap = 60
        vm.applyStartSetup(StartSetupFlow.Picks(who: .thisPhone, pace: pace, sound: sound))
        await vm.startNewQuiz(daily: daily ? Self.day : nil)
        if daily { #expect(vm.activeDaily != nil, "not a daily round") }
        return (vm, network, clock)
    }

    /// WHY: the founder's report. Quick + quiet, in an ordinary round and in
    /// the daily challenge: the question shows its 5 s (pick) or 15 s (type)
    /// countdown from its first frame, and no pause.
    @Test("quick and quiet: the countdown runs and there is no pause", arguments: [true, false], [false, true])
    func quickQuiet(mcq: Bool, daily: Bool) async {
        let question = mcq ? Question.previewMCQ : Fixtures.makeQuestion(id: "q_001")
        let (vm, _, _) = await start(sound: .quiet, question: question, daily: daily)
        #expect(vm.quizState == .askingQuestion)
        let seconds = mcq ? QuizViewModel.quickChoiceDeadline : QuizViewModel.quickTypedDeadline
        await pumpUntil({ vm.answerWindowTotal == seconds }, "no quick countdown on the question")
        #expect(vm.answerWindowRemaining == seconds)
        #expect(vm.questionStripPhase(vm.listenPhase(for: question)) != nil, "the countdown has no strip to show in")
        #expect(!vm.offersPause, "a pause in the quick game")
        vm.taskBag.cancelAll()
    }

    /// WHY: by voice the read question opens its think window, and the quick
    /// game offers no pause, the daily challenge included.
    @Test("quick by voice: the think window runs and there is no pause", arguments: [false, true])
    func quickVoice(daily: Bool) async {
        let (vm, _, _) = await start(sound: .voice, question: Fixtures.makeQuestion(id: "q_001"), daily: daily)
        await pumpUntil({ vm.thinkingTimeCountdown > 0 || vm.isAnswerCaptureActive }, "no think window after the read")
        #expect(vm.isQuickGame)
        #expect(!vm.offersPause, "a pause in the quick game")
        vm.taskBag.cancelAll()
    }

    /// WHY: the daily challenge's own end screen reads its marks: a question
    /// whose time ran out is a miss there, as the server stores it (a skip,
    /// not known), never a gap.
    @Test("daily, quick and quiet: a question whose time ran out is a miss on the round's marks")
    func dailyTimeoutIsAMiss() async {
        let question = Question.previewMCQ
        let (vm, network, clock) = await start(sound: .quiet, question: question, daily: true)
        network.mockResponse = QuizResponse(
            success: true,
            message: "",
            session: Fixtures.makeQuizSession(),
            currentQuestion: Fixtures.makeQuestion(id: "q_next", text: "Next?"),
            evaluation: Evaluation(
                userAnswer: "", result: .skipped, points: 0, correctAnswer: "1989",
                questionId: question.id, explanation: nil
            ),
            feedbackReceived: [],
            audio: nil
        )
        await pumpUntil({ vm.answerWindowRemaining == QuizViewModel.quickChoiceDeadline }, "no countdown")
        await clock.advance(by: .seconds(QuizViewModel.quickChoiceDeadline))
        await pumpUntil({ vm.quickSkipNote != nil }, "the time ran out without moving on")
        #expect(network.capturedTextInputInput == "skip", "the server records a skip, a miss on its marks")
        #expect(vm.localDailyMarks == [false], "the end screen's marks before the server summary")
        #expect(vm.activeDaily != nil, "the round lost its daily end")
        vm.taskBag.cancelAll()
    }

    /// WHY: "With explanations" keeps the daily challenge as it was: no
    /// deadline on a quiet question, and the pause stays.
    @Test("daily with explanations: no deadline, the pause stays")
    func dailyExplained() async {
        let (vm, _, clock) = await start(pace: .explained, sound: .quiet, question: Question.previewMCQ, daily: true)
        await clock.advance(by: .seconds(60))
        #expect(vm.answerWindowTotal == 0)
        #expect(vm.quizState == .askingQuestion)
        #expect(vm.offersPause)
        vm.taskBag.cancelAll()
    }

    /// WHY: since founder 2026-12-02 a round with kids follows the pace
    /// too: Timed is the quick game (no pause, longer limits per age, see
    /// QuickGameKidsTests), Relaxed keeps the pause.
    @Test("a family session follows the pace", arguments: [true, false])
    func familyFollowsPace(quick: Bool) {
        let vm = Fixtures.makeViewModel()
        vm.settings.quickGame = quick
        var session = Fixtures.makeQuizSession()
        session.ageBand = "kids_7_9"
        vm.currentSession = session
        #expect(vm.isQuickGame == quick)
        #expect(vm.offersPause == !quick)
    }
}
