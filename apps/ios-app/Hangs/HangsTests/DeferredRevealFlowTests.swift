//
//  DeferredRevealFlowTests.swift
//  HangsTests
//
//  #132 Track E — deferred answer reveal. The founder-decided behavior under
//  test: with "Odhalenie odpovedí = Na konci sady" there is NO interstitial —
//  no result screen, no spoken verdict — the next question appears immediately
//  after an answer/skip, and the whole set is revealed once, on the recap.
//  The default (per-question) flow must be bit-for-bit today's flow.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

// MARK: - Helpers (self-contained per the race-tests convention)

/// Wait for state that sits behind an audio HARDWARE settle — the deliberate
/// real `Task.sleep` in `advanceToNextQuestionOrFinish` and the audio mock's
/// 0.1 s playback (#180 track A keeps those on real time on purpose). No
/// scheduler-turn pump can outlast a real sleep, so this is the one wait in
/// this file with a wall clock; every quiz timer is parked on a `TestClock`,
/// so nothing else here can race it.
@MainActor
private func waitForAudioSettle(
    _ predicate: @MainActor () -> Bool,
    timeoutMillis _: Int = 0,
    _ comment: Comment? = nil,
    sourceLocation: SourceLocation = #_sourceLocation
) async {
    await pumpUntil(predicate, turns: 5000, comment ?? "audio-settle wait never reached its state", sourceLocation: sourceLocation)
}

@MainActor
private func makeResponse(
    result: Evaluation.EvaluationResult,
    userAnswer: String = "Test",
    nextQuestion: Question? = Fixtures.makeQuestion(id: "q_next", text: "Next question?"),
    sessionPhase: String = "asking",
    explanation: String? = "Because the test says so.",
    audio: AudioInfo? = nil
) -> QuizResponse {
    QuizResponse(
        success: true,
        message: "Input processed",
        session: Fixtures.makeQuizSession(phase: sessionPhase),
        currentQuestion: nextQuestion,
        evaluation: Evaluation(
            userAnswer: userAnswer,
            result: result,
            points: result == .correct ? 1.0 : 0.0,
            correctAnswer: "Expected Answer",
            questionId: "q_001",
            explanation: explanation,
            headlineAnswer: nil
        ),
        feedbackReceived: [],
        audio: audio
    )
}

@MainActor
private func makeDeferredViewModel() -> (QuizViewModel, MockNetworkService) {
    // #180 track A: a `TestClock` nobody advances. These tests are about the
    // reveal FLOW, so no quiz timer (thinking time, dead-air cap,
    // auto-advance) may fire underneath and move the state out from under an
    // assertion while the shared main actor is busy with parallel suites.
    let (vm, network) = Fixtures.makeViewModelWithNetwork(clock: AnyClock(TestClock()))
    // The hardware settle in the advance and the audio mock's playback are
    // collapsed too (#264): waits below are turn-bounded, not wall-clock.
    vm.settleClock = AnyClock(ImmediateClock())
    (vm.audioService as? MockAudioService)?.playbackDurationNs = 0
    vm.settings.answerRevealMode = .endOfSet
    vm.currentSession = Fixtures.makeQuizSession()
    vm.currentQuestion = Fixtures.makeQuestion()
    return (vm, network)
}

// MARK: - Deferred flow

@Suite("Deferred reveal — no interstitial, immediate advance (#132 E)")
@MainActor
struct DeferredRevealFlowTests {
    /// The core founder decision: submitted answer → next question, with the
    /// result screen never mounted in between.
    @Test("an evaluated answer advances straight to the next question")
    func answerAdvancesWithoutResultScreen() async throws {
        let (vm, _) = makeDeferredViewModel()
        vm.quizState = .processing

        await vm.handleQuizResponse(makeResponse(result: .correct))

        await waitForAudioSettle({ vm.quizState == .askingQuestion }, "never advanced to the next question")
        #expect(vm.currentQuestion?.id == "q_next")
        #expect(!vm.quizState.isShowingResult)
    }

    /// A skip is part of the set flow too — neutral entry, same immediate advance.
    @Test("a skip records a neutral entry and advances")
    func skipRecordsNeutralEntryAndAdvances() async throws {
        let (vm, _) = makeDeferredViewModel()
        vm.quizState = .skipping

        await vm.handleQuizResponse(makeResponse(result: .skipped, userAnswer: ""))

        await waitForAudioSettle({ vm.quizState == .askingQuestion }, "never advanced after the skip")
        #expect(vm.recapEntries.count == 1)
        #expect(vm.recapEntries[0].wasSkipped)
        #expect(vm.recapEntries[0].userAnswerDisplay == nil, "a skip said nothing (#131 D)")
    }

    /// Last question: the evaluation lands directly on the recap —
    /// `.processing → .finished` with no result screen (the new edge).
    @Test("the last answer finishes the quiz directly")
    func lastAnswerFinishesDirectly() async throws {
        let (vm, _) = makeDeferredViewModel()
        vm.quizState = .processing

        await vm.handleQuizResponse(makeResponse(
            result: .incorrect,
            nextQuestion: nil,
            sessionPhase: "finished"
        ))

        await waitForAudioSettle({ vm.quizState == .finished }, "never reached .finished")
        #expect(vm.recapEntries.count == 1)
    }

    /// No audible interstitial either: the response's feedback audio (the
    /// spoken verdict) must never play in deferred mode — it gives the answer
    /// away before the recap.
    @Test("the spoken verdict is suppressed in deferred mode")
    func feedbackAudioSuppressed() async throws {
        let (vm, _) = makeDeferredViewModel()
        vm.quizState = .processing
        let audio = AudioInfo(
            feedbackUrl: nil,
            feedbackAudioBase64: Data("verdict".utf8).base64EncodedString(),
            questionUrl: nil,
            format: "opus"
        )

        await vm.handleQuizResponse(makeResponse(result: .correct, audio: audio))
        await waitForAudioSettle { vm.quizState == .askingQuestion }

        let mockAudio = vm.audioService as! MockAudioService
        #expect(mockAudio.playOpusCallCount == 0, "the verdict was spoken — an audible interstitial")
    }

    /// Entries accumulate across the whole set, numbered 1-based in order.
    @Test("entries accumulate in order across the set")
    func entriesAccumulateInOrder() async throws {
        let (vm, _) = makeDeferredViewModel()

        vm.quizState = .processing
        await vm.handleQuizResponse(makeResponse(result: .correct))
        await waitForAudioSettle { vm.quizState == .askingQuestion }

        vm.quizState = .skipping
        await vm.handleQuizResponse(makeResponse(result: .skipped, userAnswer: ""))
        await waitForAudioSettle { vm.recapEntries.count == 2 }

        #expect(vm.recapEntries.map(\.id) == [1, 2])
        #expect(vm.recapEntries[0].isCorrect)
        #expect(vm.recapEntries[1].wasSkipped)
    }
}

// MARK: - Per-question mode regression

@Suite("Per-question mode is unchanged by #132 E")
@MainActor
struct PerQuestionModeRegressionTests {
    /// The default flow must still mount the result screen — the deferred
    /// branch may only fire on the explicit opt-in.
    @Test("default mode still shows the result screen")
    func defaultModeShowsResult() async throws {
        let (vm, _) = Fixtures.makeViewModelWithNetwork()
        vm.settings.autoAdvanceDelay = 5
        vm.currentSession = Fixtures.makeQuizSession()
        vm.currentQuestion = Fixtures.makeQuestion()
        vm.quizState = .processing

        await vm.handleQuizResponse(makeResponse(result: .correct))

        #expect(vm.quizState.isShowingResult, "per-question mode must keep today's result screen")
        // The recap ledger still records (a mid-set flip to deferred must
        // yield a full recap).
        #expect(vm.recapEntries.count == 1)
        vm.taskBag.cancelAll() // don't leak the auto-advance task into other suites
    }

    /// The latent Play-Again bug this feature would have inherited: the
    /// completion tallies (and now the recap ledger) must reset when a new
    /// quiz starts WITHOUT passing through resetState (.finished → Play Again).
    @Test("a new quiz starts with a fresh ledger and fresh tallies")
    func playAgainClearsLedger() async throws {
        let (vm, _) = makeDeferredViewModel()
        vm.quizState = .processing
        await vm.handleQuizResponse(makeResponse(result: .correct))
        await waitForAudioSettle { vm.recapEntries.count == 1 }
        vm.quizState = .finished

        await vm.startNewQuiz()

        #expect(vm.recapEntries.isEmpty, "recap ledger leaked into the next set")
        #expect(vm.sessionCorrectCount == 0, "completion tallies leaked into the next set")
        vm.taskBag.cancelAll()
    }
}

// MARK: - Narration

@Suite("Recap narration (#132 E)")
@MainActor
struct RecapNarrationTests {
    private func entry(
        number: Int,
        result: Evaluation.EvaluationResult,
        explanation: String? = nil,
        answer: String = "Expected Answer"
    ) -> RecapEntry {
        RecapEntry(
            number: number,
            question: Fixtures.makeQuestion(),
            evaluation: Evaluation(
                userAnswer: result == .skipped ? "" : "Said",
                result: result,
                points: 0,
                correctAnswer: answer,
                questionId: "q_001",
                explanation: explanation,
                headlineAnswer: nil
            )
        )
    }

    /// Score first, then per question: its number, its verdict + revealed
    /// answer, then its explanation, each as its own chunk.
    @Test("chunks: intro, then number, verdict line and explanation per question")
    func chunkComposition() {
        let chunks = QuizViewModel.narrationChunks(for: [
            entry(number: 1, result: .correct, explanation: "Because."),
            entry(number: 2, result: .incorrect),
            entry(number: 3, result: .skipped),
        ])

        #expect(chunks.count == 8)
        #expect(chunks[0].contains("1") && chunks[0].contains("3"), "intro carries score 1/3")
        #expect(chunks[1].contains("1"))
        #expect(chunks[2].contains("Expected Answer"))
        #expect(chunks[3] == "Because.")
        #expect(chunks[4].contains("2"))
        #expect(chunks[5].contains("Expected Answer"))
        #expect(chunks[6].contains("3"))
        #expect(chunks[7].contains("Expected Answer"))
    }

    /// Why the number is its own clip (#200): the server caches each clip by
    /// its exact text and pays ElevenLabs only on a miss. A question met at
    /// position 2 by one player and at position 5 by the next must cost the
    /// second player nothing, so every clip it narrates for that question has
    /// to be one the first player's recap already put in the cache.
    @Test("same question at another position is narrated entirely from cache")
    func sharedQuestionHitsCache() {
        let paris = { (number: Int) in
            self.entry(number: number, result: .correct, explanation: "Seine.", answer: "Paris")
        }
        let filler = { (number: Int) in self.entry(number: number, result: .incorrect, answer: "Other \(number)") }
        let firstPlayer = [filler(1), paris(2), filler(3), filler(4), filler(5)]
        let secondPlayer = [filler(1), filler(2), filler(3), filler(4), paris(5)]

        let serverCache = Set(QuizViewModel.narrationChunks(for: firstPlayer))
        let secondChunks = QuizViewModel.narrationChunks(for: secondPlayer)
        let parisClips = Array(secondChunks.suffix(3))

        #expect(parisClips.contains { $0.contains("Paris") }, "the verdict clip carries the answer")
        #expect(parisClips.allSatisfy { serverCache.contains($0) }, "uncached clips: \(parisClips.filter { !serverCache.contains($0) })")
    }

    /// The server rejects >1000-char text; long explanations split at
    /// sentence boundaries, never dropped.
    @Test("splitForTTS honors the server cap and loses no text")
    func splitHonorsCap() {
        let sentence = String(repeating: "x", count: 300) + "."
        let long = Array(repeating: sentence, count: 5).joined(separator: " ")

        let chunks = QuizViewModel.splitForTTS(long)

        #expect(chunks.allSatisfy { $0.count <= QuizViewModel.recapTTSChunkLimit })
        let rejoined = chunks.joined(separator: ". ")
        #expect(rejoined.filter { $0 == "x" }.count == long.filter { $0 == "x" }.count)
    }

    /// Playback pipeline: every chunk goes through the generic TTS endpoint.
    @Test("playRecapSummary synthesizes every chunk in order")
    func playSummarySynthesizesChunks() async throws {
        let (vm, network) = makeDeferredViewModel()
        vm.quizState = .processing
        await vm.handleQuizResponse(makeResponse(result: .correct, nextQuestion: nil, sessionPhase: "finished"))
        await waitForAudioSettle { vm.quizState == .finished }
        let expected = vm.recapNarrationChunks()

        vm.playRecapSummary()

        await waitForAudioSettle({ network.synthesizedTexts.count == expected.count }, "not all chunks were synthesized")
        #expect(network.synthesizedTexts == expected)
        await waitForAudioSettle({ !vm.isNarratingRecap }, "narration flag never cleared")
    }

    /// Mute wins everywhere TTS starts (#85) — including the recap, and
    /// including the hands-free auto-read.
    @Test("muted: no narration, auto-read included")
    func muteGatesNarration() async throws {
        let (vm, network) = makeDeferredViewModel()
        vm.quizState = .processing
        await vm.handleQuizResponse(makeResponse(result: .correct, nextQuestion: nil, sessionPhase: "finished"))
        await waitForAudioSettle { vm.quizState == .finished }

        vm.settings.isMuted = true
        vm.playRecapSummary()
        vm.autoPlayRecapIfHandsFree()

        // Give any wrongly-started narration a chance to surface — scheduler
        // turns, not real time: a narration that started would reach the
        // network mock within a few hops (#180 track A).
        for _ in 0 ..< 200 {
            await Task.yield()
        }
        #expect(network.synthesizedTexts.isEmpty, "narration started despite mute")
    }

    /// Auto-record — the hands-free signal — is always on (#200), so the recap
    /// reads itself on appear.
    @Test("hands-free mode auto-reads the recap")
    func handsFreeAutoReads() async throws {
        let (vm, network) = makeDeferredViewModel()
        vm.quizState = .processing
        await vm.handleQuizResponse(makeResponse(result: .correct, nextQuestion: nil, sessionPhase: "finished"))
        await waitForAudioSettle { vm.quizState == .finished }

        vm.autoPlayRecapIfHandsFree()

        await waitForAudioSettle({ !network.synthesizedTexts.isEmpty }, "hands-free recap never spoke")
    }
}
