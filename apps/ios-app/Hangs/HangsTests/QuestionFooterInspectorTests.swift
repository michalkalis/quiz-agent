//
//  QuestionFooterInspectorTests.swift
//  HangsTests
//
//  #131 Tracks B + C — the voice-answer question screen's footer, rebuilt after
//  the founder's 2026-07-29 TestFlight session:
//
//   B. ONE countdown from the end of the question read to submit or expiry.
//      Nothing the driver does may blank the number. (#188 G11 moved it from the
//      Record/Stop button into the listen bar: two copies of one countdown.)
//   C. Footer row = Record · Type · Skip; while recording the screen shows the
//      transcript card as its listening surface, not a second pink bar.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("QuestionView footer — countdown, row order, recording surface (#131)")
@MainActor
struct QuestionFooterInspectorTests {
    private func makeVoiceViewModel() -> QuizViewModel {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentQuestion = Question.preview // .text → voice body
        vm.settings.quickGame = true // the answer-time line belongs to a timed game
        vm.quizState = .askingQuestion
        return vm
    }

    // MARK: - Track B: one countdown, in the button

    /// The founder's rule after the field test: the countdown must survive the
    /// switch into recording. It used to be cancelled with the think timer and the
    /// screen went numberless the instant the mic opened — which is exactly when a
    /// driver most needs to know how long they have. `answerWindowRemaining` is the
    /// single value the button renders; it must be non-zero on BOTH sides of the
    /// transition.
    @Test("the countdown survives the start of recording")
    func countdownSurvivesRecordStart() async throws {
        let vm = makeVoiceViewModel()
        vm.settings.thinkingTime = 10
        vm.thinkingTimeCountdown = 7
        #expect(vm.answerWindowRemaining == 7, "thinking window is what the button shows while idle")
        #expect(vm.answerWindowTotal == 10)

        await vm.toggleRecording() // manual Record tap

        #expect(vm.quizState == .recording)
        #expect(vm.answerWindowRemaining > 0, "the number must NOT blank when the mic opens")
        #expect(vm.answerWindowTotal > 0, "…and the button's fill must still have a window to drain")
    }

    /// Founder 2026-12-10, "time belongs to the question": the ONE countdown is a
    /// line on the question card, in the think window AND while recording; the
    /// voice buttons carry no time at all.
    @Test("the countdown is a line on the question card, not text in a button")
    func countdownLivesOnTheCard() async throws {
        let vm = makeVoiceViewModel()
        vm.settings.thinkingTime = 10
        vm.thinkingTimeCountdown = 7
        let thinking = QuestionView(viewModel: vm)
        try await ViewHosting.host(thinking) {
            let tree = try thinking.inspect()
            let line = try #require(try? tree.find(viewWithAccessibilityIdentifier: "question.countdown"))
            #expect(try line.accessibilityLabel().string() == "7 seconds left", "VoiceOver reads the remaining seconds on the line")
            let button = try #require(try? tree.find(viewWithAccessibilityIdentifier: "question.record"))
            #expect(!Self.shows("7 s", in: button), "the button must show voice only, no time")
            #expect(throws: (any Error).self, "no bar is left to count it a second time") {
                try tree.find(viewWithAccessibilityIdentifier: "listen-bar")
            }
        }

        vm.quizState = .recording
        vm.recordingCountdown = 12
        #expect(vm.answerWindowRemaining == 12)
        let recording = QuestionView(viewModel: vm)
        try await ViewHosting.host(recording) {
            let tree = try recording.inspect()
            let button = try #require(try? tree.find(viewWithAccessibilityIdentifier: "question.stop"))
            #expect(!Self.shows("12 s", in: button), "the listening button shows no time either")
            let line = try #require(try? tree.find(viewWithAccessibilityIdentifier: "question.countdown"))
            #expect(try line.accessibilityLabel().string() == "12 seconds left", "the recording window never goes blank")
        }
    }

    /// Whether any text inside `view` reads `string`.
    private static func shows(_ string: String, in view: InspectableView<some MultipleViewContent>) -> Bool {
        view.findAll(ViewType.Text.self).contains { ((try? $0.string()) ?? "") == string }
    }

    /// The chip that used to carry it is gone from the voice screen — if it comes
    /// back the driver has two competing countdowns again.
    @Test("no THINK chip on the voice screen")
    func noThinkChipOnVoiceScreen() async throws {
        let vm = makeVoiceViewModel()
        vm.thinkingTimeCountdown = 8
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: (any Error).self) {
                _ = try tree.find(text: "THINK")
            }
        }
    }

    /// Expiry mid-recording stops the mic and submits what was heard, rather than
    /// silently leaving a recording running past its window.
    @Test("the recording window auto-stops and submits when it expires")
    func recordingWindowExpiryStopsAndSubmits() async throws {
        let clock = TestClock()
        let (vm, _) = Fixtures.makeViewModelWithAudio(clock: AnyClock(clock))
        vm.currentQuestion = Fixtures.makeQuestion()
        vm.currentSession = Fixtures.makeActiveSession()
        vm.quizState = .recording

        // The SHIPPED window (5 s) and cap (15 s) — driven, not shrunk (#180 track A),
        // so what is pinned is the visible window ending the recording, not the cap.
        vm.quizTimersController.startAutoStopRecordingTimer()
        #expect(vm.recordingCountdown > 0, "the window is published the moment it is armed")

        await Task.yield()
        await clock.advance(by: .seconds(Config.speechStartWindow - 1))
        #expect(vm.quizState == .recording, "the window must not expire early")

        await clock.advance(by: .seconds(1))
        await pumpUntil({ vm.quizState != .recording }, turns: 2000)
        #expect(vm.quizState != .recording, "expiry must stop the recording, not just hide the number")
    }

    // MARK: - Track C: footer row order

    /// Founder-specified order. Asserted by relative index inside the row so a
    /// re-shuffle is caught, not just presence. #171 Track C1: the order is read
    /// off the accessibility identifiers now — Type and Skip no longer render a
    /// visible word to sort by.
    @Test("footer row reads Answer · Next · Type")
    func footerRowOrder() async throws {
        let vm = makeVoiceViewModel()
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let expected = ["question.record", "question.skip", "question.textInputToggle"]
            // All three present…
            for id in expected {
                #expect(throws: Never.self, "\(id) missing from the footer") {
                    try tree.find(viewWithAccessibilityIdentifier: id)
                }
            }
            // …and in the founder's order. `findAll` walks the tree in render
            // order, so the identifiers' relative positions are the row's order.
            let order = tree.findAll(where: { view in
                guard let id = try? view.accessibilityIdentifier() else { return false }
                return expected.contains(id)
            }).compactMap { try? $0.accessibilityIdentifier() }
            #expect(order == expected, "footer order drifted: \(order)")
        }
    }

    /// #174 (founder 2026-09-09): the buttons ARE the voice hints — a driver
    /// learns "start" and "skip" by reading them, so both words must be on
    /// screen (imperative titles: "Štart" · "Preskoč" are short enough to share
    /// the row, which is why #171's icon-only Skip could come back as a word).
    /// Type is not a voice command and stays icon-only, with its word kept for
    /// VoiceOver.
    ///
    /// #194 (founder 2026-10-08) changes the primary title to "Answer" with a
    /// mic: the button says what it does, while the "start" command keeps being
    /// taught by the listen bar's chips.
    @Test("Answer and Next are words; Type is an icon with its word as label")
    func commandButtonsShowTheirWords() async throws {
        let vm = makeVoiceViewModel()
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let visible = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
            #expect(visible.contains("Answer"), "the primary button says it opens the mic to answer")
            #expect(!visible.contains("Record"), "'Record' is not a word the driver can say")
            // #257.2 (founder 2026-12-08): "Next" is written as a word, the voice
            // command that skips, so reading the button teaches it.
            #expect(visible.contains("Next"), "Next is a word button now")

            // Typing is not a voice command: an icon, its word kept for VoiceOver.
            let type = try tree.find(viewWithAccessibilityIdentifier: "question.textInputToggle")
            #expect(try type.accessibilityLabel().string() == "Type")
            #expect(!visible.contains("Type"), "typing is the icon, not a word")

            let skip = try tree.find(viewWithAccessibilityIdentifier: "question.skip")
            #expect(try skip.find(ViewType.Button.self).accessibilityLabel().string() == "Next",
                    "VoiceOver keeps the word it always read")
        }
    }

    // MARK: - The recording surface

    /// #181 finding 2 (TF build 62): the transcript card above the bar was an
    /// empty pink box on the batch path and for the first seconds of streaming,
    /// and the confirmation sheet echoes what was heard anyway. The BAR is the
    /// one recording surface now — it must be there from the first frame, on
    /// the batch path too, and no card may sit above it.
    @Test("recording shows only the answer bar — no transcript card, on the batch path either")
    func recordingShowsOnlyTheAnswerBar() async throws {
        let vm = makeVoiceViewModel()
        vm.quizState = .recording
        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self, "the bar is the recording surface") {
                try tree.find(text: "Listening…")
            }
            #expect(throws: (any Error).self, "the empty transcript card is gone") {
                try tree.find(viewWithAccessibilityIdentifier: "question.liveTranscript")
            }
        }
    }

    /// #243.6 (founder 2026-11-24) reverses TF build 90: whenever the app
    /// listens for commands the strip shows the words it listens for, so the
    /// player knows what to say.
    @Test("an armed command window lights the command buttons")
    func armedWindowLightsTheButtons() async throws {
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService()
        )
        vm.currentQuestion = Question.preview
        vm.quizState = .askingQuestion
        await vm.audioDeviceState.startSilenceDetectionListening()
        #expect(vm.commandListenerHint != nil, "precondition: a command window must be armed")

        let view = QuestionView(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            // #257.2: no bar, no words to read: the buttons themselves show that
            // the app listens, and for which word.
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "listen-bar") }
            let states = try tree.findAll(LivingVoiceButton.self).map { try $0.actualView().state }
            #expect(states.count == 3, "Answer, Next and Repeat")
            // Repeat has no audio to replay in this fixture, so it stays dimmed; the
            // other two words are heard in the think window and must be lit.
            #expect(states.filter { $0 == .listening }.count == 2, "Answer and Next are lit: \(states)")
            #expect(states.contains(.disabled), "a Repeat with nothing to replay must not look available")
        }
    }
}
