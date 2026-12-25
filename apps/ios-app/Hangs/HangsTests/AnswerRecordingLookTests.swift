//
//  AnswerRecordingLookTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-10): while the player's answer is recorded, the Answer
//  button's place is ONE full-width recording surface; the spoken-command
//  buttons are gone so recording differs from command listening; and nothing
//  above the buttons moves when recording starts or ends.
//

@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Answer recording takes the whole button row (#257)")
@MainActor
struct AnswerRecordingLookTests {
    private func makeVM(_ state: QuizState, question: Question = Question.preview) -> QuizViewModel {
        let vm = Fixtures.makeViewModel()
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.settings.quickGame = true // the answer-time line belongs to a timed game
        vm.thinkingTimeCountdown = 7
        vm.recordingCountdown = 7
        vm.quizState = state
        return vm
    }

    private func has(_ id: String, in tree: InspectableView<some MultipleViewContent>) -> Bool {
        (try? tree.find(viewWithAccessibilityIdentifier: id)) != nil
    }

    // WHY: a command button that stays lit beside the recording surface makes recording
    // look like command listening; a player would say "next" into an open answer mic.
    @Test("voice question: recording leaves only the recording button; the commands return after")
    func voiceCommandsHiddenWhileRecording() async throws {
        let vm = makeVM(.recording)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(has("question.stop", in: tree))
            for id in ["question.record", "question.skip", "question.textInputToggle"] {
                #expect(!has(id, in: tree), "\(id) must not show while the answer is recorded")
            }
            vm.quizState = .askingQuestion
            await Task.yield()
            let after = try view.inspect()
            #expect(!has("question.stop", in: after))
            for id in ["question.record", "question.skip", "question.textInputToggle"] {
                #expect(has(id, in: after), "\(id) must be back once recording ends")
            }
        }
    }

    @Test("multiple choice: recording leaves only the recording button; Next returns after")
    func mcqCommandsHiddenWhileRecording() async throws {
        let vm = makeVM(.recording, question: Question.previewMCQ)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(has("question.stop", in: tree))
            #expect(!has("question.skip", in: tree), "Next is a spoken command: not drawn while recording")
            vm.quizState = .askingQuestion
            await Task.yield()
            let after = try view.inspect()
            #expect(has("question.skip", in: after))
            #expect(!has("question.stop", in: after))
        }
    }

    // WHY (founder 2026-12-11): a player on a multiple-choice question must be able to
    // start a spoken answer at once, like on an open question; the word and the button
    // exist together. A silent quiz has neither, and no keyboard button belongs here.
    @Test("multiple choice with voice on shows Answer + Next and offers the 'answer' command")
    func mcqShowsAnswer() async throws {
        let vm = makeVM(.askingQuestion, question: Question.previewMCQ)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(has("question.record", in: tree))
            #expect(has("question.skip", in: tree))
            #expect(!has("question.textInputToggle", in: tree), "options are tapped: no Type button")
            #expect(vm.offersCommand(.answer, on: .question))
        }
    }

    @Test("a silent multiple-choice quiz shows neither Answer nor the command")
    func silentMCQHasNoAnswer() async throws {
        let vm = makeVM(.askingQuestion, question: Question.previewMCQ)
        vm.settings.silentMode = true
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(!has("question.record", in: tree))
            #expect(has("question.skip", in: tree))
            #expect(!vm.offersCommand(.answer, on: .question))
        }
    }

    @Test("tapping Answer on multiple choice starts the recording")
    func tappingAnswerOnMCQRecords() async throws {
        let vm = makeVM(.askingQuestion, question: Question.previewMCQ)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            try view.inspect().find(viewWithAccessibilityIdentifier: "question.record").find(ViewType.Button.self).tap()
            for _ in 0 ..< 50 where vm.quizState != .recording { await Task.yield() }
            #expect(vm.quizState == .recording)
        }
    }

    // WHY: the answer time lives on the question card. A second strip between the card
    // and the buttons (the retry hint of a reopened mic, a progress line) read as a
    // second countdown and pushed the card when it appeared.
    @Test("while recording the only strip is the answer-time line on the card")
    func oneStripWhileRecording() async throws {
        let vm = makeVM(.recording)
        vm.recordingCoordinator.emptyAnswerRetryHintQuestionKey = Question.preview.id // a hint that used to add a line
        #expect(vm.showsEmptyAnswerRetryHint)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(!has("question.voiceNote", in: tree), "no note line between the card and the buttons")
            #expect(!has("question.processingIndicator", in: tree), "no spinner while the mic is open")
            #expect(tree.findAll(QuestionCountdownLine.self).count == 1)
        }
    }

    // WHY (founder 2026-12-11): a "didn't catch that" while the mic is open must still reach
    // the player, but a line above the buttons made the content jump: it lives in the bar.
    @Test("voice question: a recording hint replaces 'Listening…' inside the bar, with no note line")
    func hintInsideBar() async throws {
        let vm = makeVM(.recording)
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let plain = try view.inspect().find(viewWithAccessibilityIdentifier: "question.stop.label")
            #expect(try plain.text().string() == "Listening…", "no hint: the word stays")
            vm.recordingCoordinator.emptyAnswerRetryHintQuestionKey = Question.preview.id
            await Task.yield()
            let tree = try view.inspect()
            let label = try tree.find(viewWithAccessibilityIdentifier: "question.stop.label")
            #expect(try label.text().string() == "Didn't catch that")
            #expect(!has("question.voiceNote", in: tree), "the hint is not also a separate line")
        }
    }

    @Test("multiple choice: a recording hint replaces 'Listening…' inside the bar, with no note line")
    func mcqHintInsideBar() async throws {
        let vm = makeVM(.recording, question: Question.previewMCQ)
        vm.recordingCoordinator.emptyAnswerRetryHintQuestionKey = Question.previewMCQ.id
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let label = try tree.find(viewWithAccessibilityIdentifier: "question.stop.label")
            #expect(try label.text().string() == "Didn't catch that")
            #expect(!has("question.voiceNote", in: tree))
        }
    }

    // WHY: swapping the word must not resize the bar (the card above would jump).
    @Test("the bar is the same size with the hint as with the word")
    func barSizeIgnoresHint() {
        func size(_ hint: QuestionVoiceNote?) -> CGSize {
            UIHostingController(rootView: ListeningAnswerButton(level: RecordingInputLevel(), forceStill: true, hint: hint) {})
                .sizeThatFits(in: CGSize(width: 358, height: 2000))
        }
        #expect(size(.answerDidNotCatch) == size(nil))
        #expect(size(.spelling) == size(nil))
    }

    // WHY: the founder saw the card and the question jump when recording began.
    // The footer's height must be the same in both states, with and without a hint.
    @Test("the footer keeps its height when recording starts and ends")
    func footerHeightIsStable() {
        let vm = makeVM(.askingQuestion)
        let asking = Self.footerHeight(vm)
        vm.quizState = .recording
        #expect(Self.footerHeight(vm) == asking, "recording must not change what sits above the buttons")
        vm.recordingCoordinator.emptyAnswerRetryHintQuestionKey = Question.preview.id
        #expect(Self.footerHeight(vm) == asking, "a retry hint must not add a line while recording")
        vm.recordingCoordinator.emptyAnswerRetryHintQuestionKey = nil
        #expect(Self.footerHeight(vm) == asking, "and the footer is the same without the hint")
        vm.quizState = .askingQuestion
        #expect(Self.footerHeight(vm) == asking, "and the height is the same after it ends")
    }

    // MARK: - #263 loading sign and "didn't catch" (founder 2026-12-14)

    // WHY: the grey 3 pt line was not recognised as loading ("I don't know what is
    // happening"). The Answer button carries a spinner instead, and the button keeps
    // its size so the card and the row do not jump when work starts or ends.
    @Test("processing and skipping put a spinner in the Answer button and keep the footer height",
          arguments: [QuizState.processing, .skipping])
    func spinnerInAnswerButton(state: QuizState) async throws {
        let vm = makeVM(.askingQuestion)
        let idle = Self.footerHeight(vm)
        vm.quizState = state // the held call: the state stays until the test moves it on
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let answer = try tree.find(viewWithAccessibilityIdentifier: "question.record")
            #expect(throws: Never.self, "the spinner is in the Answer button, not a line beside it") {
                _ = try answer.find(viewWithAccessibilityIdentifier: "question.processingIndicator")
            }
            let button = try answer.find(LivingVoiceButton.self).actualView()
            #expect(button.state == .disabled && button.busyLabel != nil, "Answer is locked and shows the busy look")
        }
        #expect(Self.footerHeight(vm) == idle, "the spinner must not change the footer height")
        vm.quizState = .askingQuestion
        #expect(Self.footerHeight(vm) == idle, "nor when it goes away")
    }

    // WHY: the spinner replaces the word in the same button; if the word left the
    // layout the button would resize and move its neighbours.
    @Test("a busy living button keeps the size of the idle one")
    func busyButtonKeepsSize() {
        func size(_ busy: LocalizedStringKey?) -> CGSize {
            UIHostingController(rootView: HStack {
                LivingVoiceButton(title: "Answer", state: busy == nil ? .idle : .disabled, forceStill: true, busyLabel: busy) {}
                LivingVoiceButton(title: "Next (skip question)", role: .secondary, forceStill: true) {}
                    .fixedSize(horizontal: true, vertical: false)
            })
            .sizeThatFits(in: CGSize(width: 358, height: 2000))
        }
        #expect(size("Processing…") == size(nil))
    }

    // WHY: a silent quiz has no Answer button; without a fallback the player would
    // see no sign of work at all.
    @Test("a silent quiz shows the spinner in Next instead")
    func silentSpinnerInNext() async throws {
        let vm = makeVM(.processing)
        vm.settings.silentMode = true
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(!has("question.record", in: tree))
            let next = try tree.find(viewWithAccessibilityIdentifier: "question.skip")
            #expect(throws: Never.self) { _ = try next.find(viewWithAccessibilityIdentifier: "question.processingIndicator") }
        }
    }

    // WHY: the transient "Didn't catch that" line flashed too briefly to read and moved
    // the question card; the amber glow alone tells a missed command now.
    @Test("an unmatched spoken command adds no note line and does not change the footer height")
    func unmatchedCommandAddsNoLine() async {
        let vm = makeVM(.askingQuestion)
        let before = Self.footerHeight(vm)
        await vm.voiceCommandCoordinator.handleCommandTranscript(
            CommandTranscript(text: "completely unrelated words", isFinal: true))
        #expect(vm.voiceFeedbackPhase == .unmatched, "the amber glow still fires for the miss")
        #expect(vm.questionVoiceNote(phase: nil) == nil)
        #expect(Self.footerHeight(vm) == before, "the card above must not move")
    }

    private static func footerHeight(_ vm: QuizViewModel) -> CGFloat {
        let host = UIHostingController(rootView: FooterHost(viewModel: vm))
        return host.sizeThatFits(in: CGSize(width: 390, height: 2000)).height
    }

    // WHY: the bars must follow the real mic, newest on the right, and stand still
    // (independent of the level) under Reduce Motion.
    @Test("level bars: louder is taller, newest sample is on the right, still bars ignore the level")
    func levelBars() {
        let quiet = LevelBars.heights(history: [0, 0, 0], count: 5)
        let loud = LevelBars.heights(history: [0, 0, 1], count: 5)
        #expect(quiet.allSatisfy { $0 == LevelBars.floor }, "silence is a row of dots, not nothing")
        #expect(loud.last == 1 && loud.dropLast().allSatisfy { $0 == LevelBars.floor }, "the newest sample is the rightmost bar")
        #expect(LevelBars.stillHeights(count: 5) == LevelBars.stillHeights(count: 5))
    }
}

private struct FooterHost: View {
    @ObservedObject var viewModel: QuizViewModel
    @State private var showTextInput = false
    @State private var textAnswer = ""
    @State private var submittedAnswer = ""
    @FocusState private var focused: Bool

    var body: some View {
        QuestionVoiceFooter(
            viewModel: viewModel,
            showTextInput: $showTextInput,
            textAnswer: $textAnswer,
            submittedAnswer: $submittedAnswer,
            isTextFieldFocused: $focused
        )
    }
}
