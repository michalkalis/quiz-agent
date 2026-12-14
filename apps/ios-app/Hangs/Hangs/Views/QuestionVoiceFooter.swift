//
//  QuestionVoiceFooter.swift
//  Hangs
//
//  The pinned bottom stack of the voice-answer question screen, extracted from
//  QuestionView in #131 so the screen's two biggest changes live in one readable
//  place instead of growing an already-900-line view.
//
//  Founder spec, 2026-07-29 TestFlight test:
//
//   - Track B — ONE countdown, from the end of the question read to submit or
//     expiry. (#188 G11 moved it from the Record button into the listen bar,
//     see `recordButton`.) It used to live IN the Record button (`HangsPrimaryButton`'s #108B
//     fill + seconds chip, the same treatment as Confirm / Next question). The
//     Stop state keeps it running: `viewModel.answerWindowRemaining` switches
//     from the think/answer window to the recording window without ever going
//     blank, so nothing the driver does — tapping Record, saying "start",
//     replaying, a state wobble — makes the number disappear.
//
//   - #224 (canvas E1): Answer and Type are equal labelled buttons side by side,
//     Skip is an icon-only round control at the end.
//
//   - Track C — the footer row reads Record · Type · Skip. "Type answer instead"
//     lost its floating slot in the audio strip and became a compact secondary
//     button next to the other two.
//
//   - Track C — while recording there is NO pink "LISTENING — SAY YOUR ANSWER"
//     bar. The transcript card IS the recording surface, so it carries the
//     listening affordance itself (waveform + pink accent header) and appears the
//     moment recording starts, not when the first STT partial arrives.
//
//  #179 D1 (founder pick 2026-09-15) REVERSES that last point. The bar is now the
//  ONE state surface of the question screen and it holds its slot through all
//  four states — reading, thinking, listening, evaluating — identically on MCQ
//  and here; a bar that disappeared mid-answer is what made the screen read as
//  frozen.
//
//  #181 (founder, TF build 62, 2026-09-15): the transcript card above the bar is
//  GONE. It sat empty on the batch path and for the first seconds of streaming,
//  and the confirmation sheet shows what was heard anyway — so it was a blank
//  pink box that read as "the app is not hearing me". The bar is the only
//  recording surface now.
//

import SwiftUI

struct QuestionVoiceFooter: View {
    @Environment(\.openURL) private var openURL
    @ObservedObject var viewModel: QuizViewModel

    @Binding var showTextInput: Bool
    @Binding var textAnswer: String
    /// What the driver just submitted, echoed by the confirmation sheet while the
    /// answer is graded ("You said: …"). Written here for the typed path; the
    /// voice and MCQ paths write it in `QuestionView`.
    @Binding var submittedAnswer: String
    var isTextFieldFocused: FocusState<Bool>.Binding
    var compact: Bool = false

    /// #194 canvas: the footer shares the screen's 16pt edge.
    private static let gutter = Theme.Hangs.Spacing.md
    static let pairTypeCap = DynamicTypeSize.xLarge
    /// Glyph size of the send control.
    private static let glyphSize: CGFloat = 17
    /// Bg-Typed: the typed answer reads larger than body text.
    private static let typedAnswerSize: CGFloat = 20

    /// #194 R-Question: the row is 56pt tall; a short container keeps the
    /// older 48pt so the question keeps its room.
    private var rowHeight: CGFloat { compact ? QuestionSkipButton.compactRowHeight : QuestionSkipButton.rowHeight }

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            // 2026-11-21: once a month, the voice answers are used up. Shown in
            // both states, because Answer now opens the typed field.
            if viewModel.showsVoiceLimitNotice {
                VoiceLimitNotice(voiceOnly: viewModel.usesVoiceOnlyLimit, onPlus: viewModel.openPaywallFromVoiceLimitNotice)
                    .padding(.horizontal, Self.gutter)
                    .transition(.opacity)
            }

            // Silent mode (founder 2026-11-22): typing is the only way to
            // answer, so there is no Answer. #253.1: Type opens the field; a
            // keyboard that opened by itself covered the question.
            if showTextInput || viewModel.isSilentMode {
                // TF build 90 (founder): typing is its own calm state: the
                // countdown stands still above the field, send and Skip sit on
                // the keyboard.
                statusLine
                    .padding(.horizontal, Self.gutter)
                if showTextInput {
                    textInputRow
                } else {
                    actionRow
                        .padding(.horizontal, Self.gutter)
                }
            } else {
                // #122: light sweep strip, glows only during feedback.
                // While the answer is recorded the strip is not drawn, but its 4 pt
                // stay: the card and the buttons must not move (founder 2026-12-10).
                GlowSweepLine(phase: viewModel.voiceFeedbackPhase)
                    .opacity(isRecording ? 0 : 1)
                    .padding(.horizontal, Self.gutter)

                statusLine
                    .padding(.horizontal, Self.gutter)

                actionRow
                    .padding(.horizontal, Self.gutter)
            }
        }
        .animation(.easeInOut(duration: 0.25), value: note)
        .animation(.easeInOut(duration: 0.25), value: isEvaluating || isSkipping)
    }

    /// #257.2: the line between the card and the buttons. Not a bar: it holds
    /// only what a button cannot say (`QuestionVoiceNote`), the low progress
    /// line while an answer is graded or a skip loads. The answer time is not
    /// here: it is the line on the question card.
    @ViewBuilder private var statusLine: some View {
        if isEvaluating || isSkipping {
            QuestionProgressLine(label: isSkipping ? "Skipping the question" : "Processing…")
                .transition(.opacity)
        } else if let note {
            QuestionVoiceNoteLine(note: note, onTurnOn: turnOnCommands, onOpenSettings: openSystemSettings)
                .transition(.opacity)
        }
    }

    private var commandPhase: QuestionListenPhase? {
        QuestionListenPhase.current(
            quizState: viewModel.quizState,
            answerWindowRemaining: viewModel.answerWindowRemaining,
            answerWindowTotal: viewModel.answerWindowTotal,
            answerKind: .open,
            isReadingQuestion: viewModel.isReadingQuestion
        )
    }

    /// The hint of an open answer mic (didn't catch / spelling): shown inside the
    /// recording button, never as a line (founder 2026-12-11).
    private var recordingHint: QuestionVoiceNote? {
        isRecording ? viewModel.questionVoiceNote(phase: commandPhase) : nil
    }

    private var note: QuestionVoiceNote? {
        // Recording: the only strip is the answer-time line on the card.
        guard !viewModel.isSilentMode, !isRecording else { return nil }
        return viewModel.questionVoiceNote(phase: commandPhase)
    }

    // MARK: - Action row (Answer · Next · Type)

    private var actionRow: some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            if !viewModel.isSilentMode {
                recordButton
            }
            // #257 (founder 2026-12-10): while the answer is recorded the
            // recording surface owns the whole row, so it differs from command
            // listening; the command buttons come back when recording ends.
            if !isRecording {
                nextButton
                typeButton
            }
        }
        // Answer and Next read as a pair, so both labels scale together: capped at
        // the size where "Odpovedz" still fits beside "Ďalšia" without shrinking.
        .dynamicTypeSize(...Self.pairTypeCap)
    }

    /// Manual override (54.3): `toggleRecording` starts recording immediately from
    /// `.askingQuestion` and stops + submits from `.recording`. Auto-record still
    /// fires on its own via `startRecordingOrTimer()`.
    ///
    /// #257.2 (founder 2026-12-08): a living voice button. The word "Answer" is
    /// the voice command that opens the mic
    /// (it lights while the app listens for it); while the mic is open it reads
    /// "Listening…" in the pink answer hue, its orb follows the real input level,
    /// and a tap ends the recording (it replaced the Stop button).
    @ViewBuilder private var recordButton: some View {
        QuestionAnswerButton(
            viewModel: viewModel,
            phase: commandPhase,
            height: rowHeight,
            hint: recordingHint,
            // 2026-11-21: with the voice answers used up, Answer opens the
            // typed field instead of a mic the server would refuse.
            onMicClosed: openTypedAnswer
        )
    }

    /// #257.2: "Next" written as a word, the voice command that skips the question.
    private var nextButton: some View {
        CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
            LivingVoiceButton(
                title: "Next (skip question)",
                role: .secondary,
                hue: .blue,
                state: viewModel.voiceButtonState(for: .next, phase: commandPhase, isDisabled: isRecording || isProcessing),
                level: level,
                height: rowHeight
            ) {
                Task { await viewModel.skipQuestion() }
            }
            .accessibilityIdentifier("question.skip")
            .fixedSize(horizontal: true, vertical: false)
        }
    }

    /// Typed-answer fallback (#54 task 54.18). #257.2: an icon button now (the
    /// word buttons are the voice ones); its label stays "Type" for VoiceOver.
    private var typeButton: some View {
        Button(action: openTypedAnswer) {
            Image(systemName: "keyboard")
                .font(.hangsButton)
                .foregroundColor(Theme.Hangs.Colors.ink)
                .frame(width: rowHeight, height: rowHeight)
                .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
                .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.subtleBorder, lineWidth: 1))
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .disabled(!canInteract || showTextInput)
        .opacity((canInteract && !showTextInput) ? 1 : 0.45)
        .accessibilityLabel(Text("Type"))
        .accessibilityIdentifier("question.textInputToggle")
    }

    /// The icon skip control, kept for the typed row where a word does not fit
    /// beside the field (#224 E1).
    private var skipButton: some View {
        QuestionSkipButton(
            isSkipping: isSkipping,
            isDisabled: isRecording || isProcessing,
            height: rowHeight
        ) {
            Task { await viewModel.skipQuestion() }
        }
    }

    // MARK: - Typed answer

    /// #194 Bg-Typed: a white capsule field with the ink send button beside it,
    /// under the listen bar. Founder F2 (TF build 90): Skip stays beside them,
    /// players used it while typing.
    private var textInputRow: some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            TextField("Type your answer…", text: $textAnswer)
                .font(.hangsBody(Self.typedAnswerSize, weight: .semibold))
                .foregroundColor(Theme.Hangs.Colors.ink)
                .focused(isTextFieldFocused)
                .accessibilityIdentifier("question.textField")
                .submitLabel(.send)
                .onSubmit(submitTypedAnswer)
                .limitLength($textAnswer, to: TextInputLimit.answer)
                .padding(.horizontal, Theme.Hangs.Spacing.lg)
                .frame(maxWidth: .infinity, minHeight: rowHeight)
                .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
                .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.ink, lineWidth: 1.5))

            Button(action: submitTypedAnswer) {
                Image(systemName: "arrow.up")
                    .font(.hangsBody(Self.glyphSize, weight: .bold))
                    .foregroundColor(textAnswer.isEmpty ? Theme.Hangs.Colors.muted : Theme.Hangs.Colors.textOnAction)
                    .frame(width: QuestionSkipButton.compactRowHeight, height: QuestionSkipButton.compactRowHeight)
                    .background(
                        Circle()
                            .fill(textAnswer.isEmpty ? Theme.Hangs.Colors.mutedBorder : Theme.Hangs.Colors.action)
                    )
            }
            // The field stays up while a silent answer is graded; one send.
            .disabled(textAnswer.isEmpty || !canInteract)
            .accessibilityIdentifier("question.textSubmit")

            skipButton
        }
        .padding(.horizontal, Self.gutter)
    }

    private func openTypedAnswer() {
        viewModel.beginTypingAnswer()
        showTextInput = true
        isTextFieldFocused.wrappedValue = true
    }

    private func submitTypedAnswer() {
        guard !textAnswer.isEmpty, canInteract else { return }
        let answer = textAnswer
        submittedAnswer = answer
        textAnswer = ""
        showTextInput = false
        Task { await viewModel.resubmitAnswer(answer) }
    }

    // MARK: - Commands (#237)

    private func turnOnCommands() {
        Task { await viewModel.turnOnVoiceCommandsFromListenBar() }
    }

    private func openSystemSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
    }

    // MARK: - Derived

    private var isRecording: Bool { viewModel.quizState == .recording }

    private var canInteract: Bool { viewModel.quizState == .askingQuestion }

    private var isProcessing: Bool {
        viewModel.quizState == .processing || viewModel.quizState == .skipping
    }

    private var isSkipping: Bool { viewModel.quizState == .skipping }

    /// An answer is being graded with no confirmation sheet in front of this
    /// footer — the typed path, and (invisibly, behind the sheet) the voice one.
    private var isEvaluating: Bool { viewModel.quizState == .processing }
}

/// The Answer button of the question screen's footer, shared by the open-question
/// footer and the multiple-choice one (#257, founder 2026-12-11): a living voice
/// button whose word "Answer" opens the mic; while the mic is open the full-width
/// pink "Listening…" bar, whose tap ends the recording.
struct QuestionAnswerButton: View {
    @ObservedObject var viewModel: QuizViewModel
    let phase: QuestionListenPhase?
    let height: CGFloat
    /// The hint shown inside the recording bar (didn't catch / spelling).
    var hint: QuestionVoiceNote?
    /// Tap while the voice answers are used up; `nil` on multiple choice, where
    /// the button is not offered then (see `QuizViewModel.offersCommand`).
    var onMicClosed: (() -> Void)?

    var body: some View {
        Group {
            if viewModel.quizState == .recording {
                ListeningAnswerButton(level: viewModel.recordingInputLevel, height: height, hint: hint) {
                    Task { await viewModel.toggleRecording() }
                }
                .accessibilityIdentifier("question.stop")
            } else {
                CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
                    LivingVoiceButton(
                        title: "Answer",
                        role: .primary,
                        hue: .green,
                        state: viewModel.voiceButtonState(
                            for: .answer, phase: phase,
                            isDisabled: viewModel.quizState == .skipping || viewModel.quizState == .processing
                        ),
                        level: level,
                        height: height
                    ) {
                        if viewModel.isMicClosedForAnswers, let onMicClosed {
                            onMicClosed()
                        } else {
                            Task { await viewModel.toggleRecording() }
                        }
                    }
                    .accessibilityIdentifier("question.record")
                }
            }
        }
        .frame(maxWidth: .infinity)
    }
}
