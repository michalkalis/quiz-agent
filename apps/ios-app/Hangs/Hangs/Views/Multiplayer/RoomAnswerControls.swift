//
//  RoomAnswerControls.swift
//  Hangs
//
//  #249.5 (founder 2026-11-26: "buttons like in single mode, so the layout
//  doesn't change needlessly"): a game together answers a typed-answer
//  question with solo's footer (`QuestionVoiceFooter`): Answer and the keyboard
//  button; while the mic is open solo's recording bar has the row. The answer
//  time is the line on the question card. A game together has no Next: running
//  out of time is the way to pass.
//

import SwiftUI

/// Answer · Type, or the typed field once Type is tapped (solo's footer).
struct RoomOpenAnswerControls: View {
    @ObservedObject var viewModel: RoomViewModel
    /// Values from the question screen's timeline, so the controls lock the
    /// moment the time runs out (`RoomViewModel.canAnswer` / `canSpeak`).
    let canAnswer: Bool
    let canSpeak: Bool
    var typing: FocusState<Bool>.Binding
    @State private var showsTextInput = false

    var body: some View {
        Group {
            if showsTextInput || !viewModel.typedAnswer.isEmpty {
                textInputRow
            } else {
                HStack(spacing: Theme.Hangs.Spacing.xs) {
                    if isRecording {
                        recordingBar
                    } else {
                        recordButton
                        typeButton
                    }
                }
                // Solo's pair cap: both labels fit side by side without shrinking.
                .dynamicTypeSize(...Metrics.pairTypeCap)
            }
        }
        .onChange(of: viewModel.round?.questionId) { _, _ in showsTextInput = false }
    }

    private var isRecording: Bool { viewModel.voicePhase == .recording }

    private var recordingBar: some View {
        ListeningAnswerButton(level: viewModel.inputLevel, height: QuestionSkipButton.rowHeight) {
            Task { await viewModel.toggleRecording() }
        }
        .accessibilityIdentifier("room.answer.stop")
    }

    /// The room does not listen for the word "Answer", so the button never
    /// shows solo's microphone and quotes: it is tapped.
    private var recordButton: some View {
        LivingVoiceButton(
            title: "Answer",
            state: canSpeak || (viewModel.answersByTyping && canAnswer) ? .idle : .disabled,
            height: QuestionSkipButton.rowHeight,
            busyLabel: isSending ? "Processing…" : nil
        ) {
            // A refused mic (or voice refused by the server) never leaves a
            // dead button: Answer opens typing.
            if viewModel.answersByTyping {
                openTyping()
            } else {
                Task { await viewModel.toggleRecording() }
            }
        }
        .frame(maxWidth: .infinity)
        .accessibilityIdentifier("room.answer.record")
    }

    private var isSending: Bool { viewModel.voicePhase == .sending || viewModel.submittingAnswer != nil }

    /// Solo's keyboard button; its name stays "Type" for VoiceOver.
    private var typeButton: some View {
        Button(action: openTyping) {
            Image(systemName: "keyboard")
                .font(.hangsButton)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .frame(width: QuestionSkipButton.rowHeight, height: QuestionSkipButton.rowHeight)
                .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
                .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.subtleBorder, lineWidth: 1))
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .disabled(!canType)
        .opacity(canType ? 1 : Metrics.dimmed)
        .accessibilityLabel(Text("Type"))
        .accessibilityIdentifier("room.answer.type")
    }

    private var canType: Bool { canAnswer && viewModel.voicePhase == .idle }

    /// Solo's typed row: a capsule field and the round send button beside it.
    private var textInputRow: some View {
        let empty = viewModel.typedAnswer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        return HStack(spacing: Theme.Hangs.Spacing.xs) {
            TextField("Type your answer…", text: $viewModel.typedAnswer)
                .font(.hangsBody(Metrics.typedAnswerSize, weight: .semibold))
                .foregroundColor(Theme.Hangs.Colors.ink)
                .focused(typing)
                .submitLabel(.send)
                .onSubmit { Task { await viewModel.submitTypedAnswer() } }
                .limitLength($viewModel.typedAnswer, to: RoomViewModel.maxAnswerLength)
                .padding(.horizontal, Theme.Hangs.Spacing.lg)
                .frame(maxWidth: .infinity, minHeight: QuestionSkipButton.rowHeight)
                .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
                .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.ink, lineWidth: 1.5))
                .accessibilityIdentifier("room.answer.field")
            Button {
                Task { await viewModel.submitTypedAnswer() }
            } label: {
                Group {
                    if viewModel.submittingAnswer != nil {
                        ProgressView().tint(Theme.Hangs.Colors.textOnAction)
                    } else {
                        Image(systemName: "arrow.up")
                            .font(.hangsBody(Metrics.glyphSize, weight: .bold))
                    }
                }
                .foregroundColor(empty ? Theme.Hangs.Colors.muted : Theme.Hangs.Colors.textOnAction)
                .frame(width: QuestionSkipButton.compactRowHeight, height: QuestionSkipButton.compactRowHeight)
                .background(Circle().fill(empty ? Theme.Hangs.Colors.mutedBorder : Theme.Hangs.Colors.action))
            }
            .buttonStyle(.plain)
            .disabled(empty)
            .accessibilityLabel(Text("Send answer"))
            .accessibilityIdentifier("room.answer.send")
        }
        .disabled(!canAnswer)
    }

    private func openTyping() {
        showsTextInput = true
        typing.wrappedValue = true
    }

    /// Solo's footer values (`QuestionVoiceFooter`).
    private enum Metrics {
        static let pairTypeCap = DynamicTypeSize.xLarge
        static let glyphSize: CGFloat = 17
        static let typedAnswerSize: CGFloat = 20
        static let dimmed = 0.45
    }
}
