//
//  QuestionReportSheet.swift
//  Hangs
//
//  #255 (founder 2026-12-02): a player reports a problem with a question from
//  the quiz ⋯ menu. A stock sheet: the eight reasons as an optional
//  multi-select list (tap = checkmark), an optional note typed or dictated,
//  Send in the bar, on from the start (founder 2026-12-03: a bare flag counts).
//  Send closes the sheet at once; the outbox sends in the background and the
//  thank-you appears over the quiz (`QuestionReportNoticeView`).
//

import SwiftUI

struct QuestionReportSheet: View {
    @ObservedObject var viewModel: QuestionReportViewModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(QuestionReportReason.allCases) { reason in
                        reasonRow(reason)
                    }
                } header: {
                    // The sheet covers the question; this says which one.
                    if let questionText = viewModel.questionText {
                        Text(verbatim: questionText)
                            .font(.subheadline)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .textCase(nil)
                            .accessibilityIdentifier("report.question")
                    }
                }
                .listRowBackground(Theme.Hangs.Colors.bgCard)

                Section {
                    noteField
                } footer: {
                    if let hint = dictationHint {
                        Text(hint)
                            .accessibilityIdentifier("report.micHint")
                    }
                }
                .listRowBackground(Theme.Hangs.Colors.bgCard)
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
            .navigationTitle("Report question")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                // The system title is cut with "…" between two word buttons on
                // a small phone in Ukrainian; this one shrinks to fit instead.
                ToolbarItem(placement: .principal) {
                    Text("Report question")
                        .font(.headline)
                        .lineLimit(1)
                        .minimumScaleFactor(0.75)
                        .accessibilityAddTraits(.isHeader)
                }
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", action: cancel)
                        .accessibilityIdentifier("report.cancel")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Send", action: send)
                        .accessibilityIdentifier("report.send")
                }
            }
        }
        .presentationDetents([.large])
        .onDisappear {
            // Every way out (swipe, Cancel, Send) releases the shared mic.
            Task { await viewModel.stopDictation() }
        }
    }

    // MARK: - Rows

    private func reasonRow(_ reason: QuestionReportReason) -> some View {
        let selected = viewModel.isSelected(reason)
        return Button {
            viewModel.toggle(reason)
        } label: {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                Text(reason.label)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .frame(maxWidth: .infinity, alignment: .leading)
                Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(selected ? Theme.Hangs.Colors.ink : Theme.Hangs.Colors.muted)
                    .imageScale(.large)
                    .accessibilityHidden(true)
            }
            .contentShape(.rect)
        }
        .accessibilityAddTraits(selected ? .isSelected : [])
        .accessibilityIdentifier("report.reason.\(reason.rawValue)")
    }

    private var noteField: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
            TextField("Type or say what's wrong (optional)", text: $viewModel.text, axis: .vertical)
                .lineLimit(3 ... 6)
                .frame(minHeight: 44)
                .limitLength($viewModel.text, to: PendingQuestionReport.textLimit)
                .accessibilityIdentifier("report.text")

            if viewModel.voiceAvailable {
                micButton
            }
        }
    }

    @ViewBuilder
    private var micButton: some View {
        Button {
            Task { await viewModel.toggleDictation() }
        } label: {
            if viewModel.isDictating {
                Label("Stop", systemImage: "stop.circle.fill")
            } else if viewModel.isTranscribing {
                Label("Transcribing…", systemImage: "waveform")
            } else {
                Label("Dictate", systemImage: "mic")
            }
        }
        .buttonStyle(.borderless)
        .frame(minHeight: 44)
        .disabled(viewModel.micButtonDisabled && !viewModel.isDictating)
        .accessibilityIdentifier("report.mic")
    }

    /// Why the mic is off or what went wrong, so nobody taps a dead button.
    private var dictationHint: String? {
        let dictation = viewModel.dictation
        if dictation.isBlockedByQuizRecording {
            return String(localized: "Finish the quiz recording to dictate your note.", bundle: .interface, locale: .interface, comment: "Rating panel: mic disabled because the quiz is currently recording")
        }
        if dictation.micState == .denied {
            return String(localized: "Microphone access is off — you can still type. Enable it in Settings to dictate.", bundle: .interface, locale: .interface, comment: "Rating panel: mic disabled because permission was denied")
        }
        if dictation.didFailTranscription {
            return String(localized: "Couldn't transcribe that. Try again or type it.", bundle: .interface, locale: .interface, comment: "Dictation: the recording came back without text (offline, server error or nothing heard)")
        }
        if dictation.didHitDictationCap {
            return String(localized: "Reached the 2-minute dictation limit. Tap Dictate to add more.", bundle: .interface, locale: .interface, comment: "Rating panel: dictation auto-stopped at the 120-second cap")
        }
        return nil
    }

    // MARK: - Actions

    private func cancel() {
        dismiss()
    }

    /// Closes at once; the report goes on in the background.
    private func send() {
        let model = viewModel
        dismiss()
        Task { await model.send() }
    }
}

extension QuestionReportReason {
    /// The founder-approved labels (plan #255, 2026-12-02).
    var label: LocalizedStringKey {
        switch self {
        case .wrongFact: "The answer or a fact is wrong"
        case .source: "Problem with the source"
        case .answerRejected: "My answer should have counted"
        case .unclear: "The question is unclear"
        case .manyAnswers: "More than one answer fits"
        case .givesAway: "The question gives the answer away"
        case .language: "Language or translation mistake"
        case .repeated: "I've had this question before"
        }
    }
}

#if DEBUG
    #Preview {
        QuestionReportSheet(
            viewModel: QuestionReportViewModel(
                sessionId: "s1",
                questionId: "q1",
                questionText: "Which planet is closest to the Sun?",
                screen: .question,
                networkService: nil,
                onSend: { _ in }
            )
        )
    }
#endif
