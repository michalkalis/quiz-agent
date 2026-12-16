//
//  QuestionListenBarTests.swift
//  HangsTests
//
//  #179 D1 (founder pick 2026-09-15, variant A). The question screen spoke four
//  different bar languages in TF build 61: on MCQ there was NO bar while the
//  question was being read, on an open question the countdown hid inside the
//  Start button, on both the bar VANISHED while the answer was graded (the
//  founder's "the screen froze"), and past five completed quizzes the words
//  silently expired into a bare "LISTENING FOR COMMANDS".
//
//  So these tests are about WHICH STATE SAYS WHAT, and they assert it for both
//  question types from one state model — that is the whole point of D1. They
//  fail on the pre-#179 screen: no bar during the read, no bar while evaluating,
//  no words after five quizzes, and a pink bar that disappeared mid-answer on the
//  open question.
//
//  The founder's hard condition is here too: the bar may grow a chip row, but the
//  bottom action row must stay on ONE line.
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

// MARK: - The state model

@MainActor
@Suite("QuestionListenPhase — one state model for MCQ and open (#179 D1)")
struct QuestionListenPhaseTests {
    /// The mapping IS the fix: both question types ask this one function, so a
    /// state can no longer render one way on MCQ and another way on an open
    /// question. Asserted for both answer kinds in one pass.
    @Test("every quiz state maps to the same bar state for both question types",
          arguments: [ListenBar.AnswerKind.mcq, .open])
    func mappingIsIdenticalForBothQuestionTypes(kind: ListenBar.AnswerKind) {
        func phase(_ state: QuizState, remaining: Int = 0, total: Int = 0, reading: Bool = false) -> QuestionListenPhase? {
            QuestionListenPhase.current(
                quizState: state,
                answerWindowRemaining: remaining,
                answerWindowTotal: total,
                answerKind: kind,
                isReadingQuestion: reading
            )
        }

        // 1 — the question is being read: no window has started draining yet.
        #expect(phase(.askingQuestion, reading: true) == .readingQuestion)
        // #208 finding 1 (TF 2026-10-16): no window AND no read (muted, no clip,
        // after a skip, a retry bridge) is NOT reading. The bar said "Reading the
        // question" while nothing spoke; it shows the command bar without a fill.
        #expect(phase(.askingQuestion) == .thinking(remaining: 0, total: 0))
        #expect(phase(.askingQuestion)?.countdown == nil, "no window runs, so none may be drawn")
        // 2 — the think window drains (#132 B: as a fill inside the bar).
        #expect(phase(.askingQuestion, remaining: 12, total: 30) == .thinking(remaining: 12, total: 30))
        // 3 — the answer mic is open.
        #expect(phase(.recording) == .listening(kind))
        // 4 — the answer is in flight.
        #expect(phase(.processing) == .evaluating)
        // #181 finding 4: a skip has NO answer to evaluate, so it must not borrow
        // state 4's caption — the bar says what is really happening.
        #expect(phase(.skipping) == .skipping)

        // Not the driver's turn — no bar at all.
        #expect(phase(.idle) == nil)
        #expect(phase(.startingQuiz) == nil)
        #expect(phase(.finished) == nil)
    }

    /// A chip is a promise that the word will be heard, so every word offered
    /// must be one the QUESTION screen actually routes. #179 finding 1: the old
    /// hint named only two of the three and swallowed "repeat" entirely.
    @Test("every state only offers commands the question screen really routes")
    func chipsOnlyOfferRoutedCommands() {
        let routed = VoiceCommandLexicon.commands(on: .question)
        #expect(routed == [.answer, .repeatQuestion, .next], "the screen's real grammar")

        for phase in [QuestionListenPhase.readingQuestion,
                      .thinking(remaining: 5, total: 30),
                      .listening(.mcq),
                      .evaluating,
                      .skipping]
        {
            for command in phase.commands {
                #expect(routed.contains(command), "\(command) is not routed on the question screen")
            }
        }

        // "repeat" and "next" work throughout; "answer" is withheld during the
        // read on purpose — saying it there cuts the question off mid-sentence.
        #expect(QuestionListenPhase.readingQuestion.commands == [.repeatQuestion, .next])
        #expect(QuestionListenPhase.thinking(remaining: 5, total: 30).commands
            == [.answer, .repeatQuestion, .next])

        // The 2026-07-28 rule: the app hears EITHER commands or the answer, never
        // both — so the two states where the mic is not on commands offer none.
        #expect(QuestionListenPhase.listening(.mcq).commands.isEmpty)
        #expect(QuestionListenPhase.listening(.open).commands.isEmpty)
        #expect(QuestionListenPhase.evaluating.commands.isEmpty)
        #expect(QuestionListenPhase.skipping.commands.isEmpty)
    }

    /// The ✕ (#173 B1) belongs to the states the driver can still act in. While
    /// the answer is graded the bar is the only thing saying the app is alive.
    @Test("only the actionable states carry the dismiss ✕")
    func evaluatingCannotBeDismissed() {
        #expect(QuestionListenPhase.readingQuestion.isDismissable)
        #expect(QuestionListenPhase.thinking(remaining: 1, total: 30).isDismissable)
        #expect(QuestionListenPhase.listening(.open).isDismissable)
        #expect(!QuestionListenPhase.evaluating.isDismissable)
        #expect(!QuestionListenPhase.skipping.isDismissable)
    }
}

// MARK: - What each state renders

@MainActor
@Suite("QuestionListenBar — caption and chips per state (#179 D1)")
struct QuestionListenBarRenderTests {
    private func host(
        _ phase: QuestionListenPhase,
        language: CommandLanguage = .english,
        showsWords: Bool = true,
        _ assertions: (InspectableView<ViewType.ClassifiedView>) throws -> Void
    ) async throws {
        let view = QuestionListenBar(phase: phase, showsWords: showsWords, language: language)
        try await ViewHosting.host(view) {
            try assertions(view.inspect())
        }
    }

    /// State 1 — the bar that did not exist. It must name what the app is doing
    /// and the two commands that work while a question is being read.
    @Test("state 1 reads the question and offers repeat + next")
    func readingQuestionState() async throws {
        try await host(.readingQuestion, language: .slovak) { tree in
            #expect(throws: Never.self) { try tree.find(text: "Reading the question") }
            let chips = try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            #expect(throws: Never.self) { try chips.find(text: "„zopakuj“") }
            #expect(throws: Never.self) { try chips.find(text: "„ďalšia“") }
            #expect(throws: (any Error).self, "answer would cut the read off mid-sentence") {
                try chips.find(text: "„odpovedz“")
            }
        }
    }

    /// State 2 — the #132 B countdown, plus all three words. #188 G11: the state
    /// is one large word and the seconds are their own large number, the ONE
    /// place the question screen counts down.
    @Test("state 2 counts the think window down and offers all three words")
    func thinkingState() async throws {
        try await host(.thinking(remaining: 32, total: 45), language: .slovak) { tree in
            #expect(throws: Never.self) { try tree.find(text: "Think") }
            let seconds = try tree.find(viewWithAccessibilityIdentifier: "listen-bar.seconds")
            #expect(try seconds.text().string() == "32 s")
            let chips = try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            for word in ["„odpovedz“", "„zopakuj“", "„ďalšia“"] {
                #expect(throws: Never.self, "\(word) missing") { try chips.find(text: word) }
            }
        }
    }

    /// State 3 — the ONE difference between the two columns of the founder's
    /// board: the answer prompt. And no chips in either, by the 2026-07-28 rule.
    @Test("state 3 prompts for the answer form and shows no command chips",
          arguments: [(ListenBar.AnswerKind.mcq, "Say 1–4 or the answer"),
                      (ListenBar.AnswerKind.mcqLetters, "Say A–D or the answer"),
                      (ListenBar.AnswerKind.open, "Say your answer")])
    func listeningState(kind: ListenBar.AnswerKind, caption: String) async throws {
        try await host(.listening(kind)) { tree in
            #expect(throws: Never.self) { try tree.find(text: caption) }
            #expect(throws: (any Error).self, "a command spoken here is not heard") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            }
        }
    }

    /// State 4 — the founder read the empty slot as a frozen screen. The bar must
    /// say it is working AND that speaking will not help, and it must spin.
    @Test("state 4 says the answer is being evaluated and that nothing need be said")
    func evaluatingState() async throws {
        try await host(.evaluating) { tree in
            #expect(throws: Never.self) { try tree.find(text: "Processing…") }
            #expect(throws: Never.self) {
                try tree.find(text: "No need to say anything")
            }
            #expect(throws: Never.self, "a still bar would read as frozen too") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.spinner")
            }
            #expect(throws: (any Error).self, "nothing is listening, so no words are on offer") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            }
        }
    }

    /// #181 finding 4 — after "Skip" the bar said "Evaluating your answer", and
    /// there was no answer. It must name the skip and what the wait is for, and
    /// still spin, so the truth does not read as a frozen screen either.
    @Test("skipping says the question is being skipped, not evaluated")
    func skippingState() async throws {
        try await host(.skipping) { tree in
            #expect(throws: Never.self) { try tree.find(text: "Skipping the question") }
            #expect(throws: Never.self) { try tree.find(text: "Loading the next question") }
            #expect(throws: (any Error).self, "there is no answer to evaluate") {
                try tree.find(text: "Processing…")
            }
            #expect(throws: Never.self) {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.spinner")
            }
            #expect(throws: (any Error).self, "nothing is listening, so no words are on offer") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            }
        }
    }

    /// The words follow the COMMAND language (#120), not the app locale — a
    /// Slovak driver must be offered words a Slovak matcher accepts.
    @Test("chips are spelled in the command language")
    func chipsFollowCommandLanguage() async throws {
        try await host(.thinking(remaining: 5, total: 30), language: .english) { tree in
            let chips = try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            #expect(throws: Never.self) { try chips.find(text: "“answer”") }
            #expect(throws: (any Error).self) { try chips.find(text: "„odpovedz“") }
        }
    }

    /// Turning the words off in Settings leaves the STATE — that was the #174
    /// rule and D1 keeps it. Only the chips go.
    @Test("hiding the words keeps the bar and its caption")
    func wordsOffKeepsTheBar() async throws {
        try await host(.thinking(remaining: 9, total: 30), showsWords: false) { tree in
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "listen-bar") }
            #expect(throws: Never.self) { try tree.find(text: "Think") }
            #expect(throws: Never.self, "the countdown is the state too") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.seconds")
            }
            #expect(throws: (any Error).self) {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar.commands")
            }
        }
    }
}

// MARK: - On the question screen

@MainActor
@Suite("QuestionView — the D1 bar while it has something to say (#179, TF build 90)")
struct QuestionViewListenBarPresenceTests {
    /// Arms the command listener the way `QuestionViewInspectorTests` does, so
    /// `commandListenerHint` is non-nil and the chips are allowed to render.
    private func makeArmedViewModel(question: Question) async -> QuizViewModel {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.quizState = .askingQuestion
        await vm.audioDeviceState.startSilenceDetectionListening()
        return vm
    }

    /// TF build 90 (founder) reverses finding 6: the read is audible, so a bar
    /// saying "Reading the question" was noise. The slot stays (nothing moves),
    /// the bar does not.
    @Test("no bar while the question is being read, on both question types",
          arguments: [Question.previewMCQ, Question.preview])
    func noBarWhileTheQuestionIsRead(question: Question) async throws {
        let vm = await makeArmedViewModel(question: question)
        vm.isPlayingQuestionTTS = true // #208: "reading" is claimed only while a read plays
        #expect(vm.answerWindowRemaining == 0, "precondition: the read is still running")

        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "listen-bar") }
            #expect(throws: (any Error).self) { try tree.find(text: "Reading the question") }
        }
    }

    /// #257.2 removed the bar from the solo question screen; it lives only in a
    /// game together. This is the ONE place that states it for the three phases
    /// that used to show it. The positive control (the same lookup finds the bar
    /// in Room) makes sure a typo'd identifier cannot make the absence pass.
    @Test("the solo question screen has no listen bar while thinking, recording or evaluating",
          arguments: [QuizState.askingQuestion, .recording, .processing])
    func soloScreenHasNoListenBar(state: QuizState) async throws {
        let vm = await makeArmedViewModel(question: Question.preview)
        vm.quizState = state
        if state == .askingQuestion {
            vm.settings.thinkingTime = 30
            vm.thinkingTimeCountdown = 12
        }
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self, "no bar on the solo screen in \(state)") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar")
            }
        }

        let room = RoomListenBar(phase: .thinking(remaining: 12, total: 30), secondsLeft: nil, showsMicOff: false)
        try await ViewHosting.host(room) {
            #expect(throws: Never.self, "control: the same lookup must find the bar in Room") {
                try room.inspect().find(viewWithAccessibilityIdentifier: "listen-bar")
            }
        }
    }

    /// Finding 1 / screenshot 3: while the answer was graded the bar disappeared
    /// (MCQ hid it on `isProcessing`, the open question footer on its command
    /// window), and the greyed-out screen read as frozen.
    @Test("the spinner is on screen while the answer is evaluated, on both question types",
          arguments: [Question.previewMCQ, Question.preview])
    func spinnerIsPresentWhileEvaluating(question: Question) async throws {
        let vm = await makeArmedViewModel(question: question)
        vm.quizState = .processing

        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            // #257.2: the hint bar is gone; the Answer button's spinner replaced "Processing…".
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "question.processingIndicator") }
        }
    }

    /// The founder's hard condition on D1: the rest of the screen must not move,
    /// and the bottom action row stays on ONE line. Structural, so it fails if
    /// the chip row ever pushes the footer into wrapping: all three controls must
    /// live in the SAME HStack, and the bar must not be inside it.
    @Test("the open question's Answer · Next · Type row stays one row with the think time on screen")
    func openQuestionFooterStaysOneRow() async throws {
        let vm = await makeArmedViewModel(question: .preview)
        vm.settings.quickGame = true
        vm.thinkingTimeCountdown = 8

        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            // Founder 2026-12-10: the think time is the line on the card.
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "question.countdown")) != nil,
                    "precondition: the countdown is on screen")

            let row = try tree.find(ViewType.HStack.self, where: { stack in
                (try? stack.find(viewWithAccessibilityIdentifier: "question.record")) != nil
                    && (try? stack.find(viewWithAccessibilityIdentifier: "question.skip")) != nil
            })
            #expect((try? row.find(viewWithAccessibilityIdentifier: "question.textInputToggle")) != nil,
                    "Type must share the row, not drop to a second line")
        }
    }

    /// The MCQ side of the same condition: the skip chip stays pinned with a
    /// taller bar on screen. #188 G9: it is the stack's last row now (an inset
    /// let the options scroll under it), always outside the options' scroll.
    @Test("the MCQ Next button stays pinned with the think time on screen")
    func mcqFooterStaysPinned() async throws {
        let vm = await makeArmedViewModel(question: .previewMCQLongOptions)
        vm.settings.quickGame = true
        vm.thinkingTimeCountdown = 8

        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self, "precondition: the think time is on screen") {
                try tree.find(viewWithAccessibilityIdentifier: "question.countdown")
            }
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "question.skip") }
            let options = try tree.find(viewWithAccessibilityIdentifier: "mcq.option.a")
                .find(ViewType.ScrollView.self, relation: .parent)
            #expect(throws: (any Error).self, "the chip never scrolls with (or over) the options") {
                try options.find(viewWithAccessibilityIdentifier: "question.skip")
            }
        }
    }
}
