//
//  AnswerConfirmationView.swift
//  Hangs
//
//  Modal sheet for confirming or re-recording a voice answer. Editorial
//  Hangs styling: cream bg, pink mono caps label, pink vertical rule + big
//  display typography for the transcript, and Hangs pill CTAs. The auto-
//  confirm countdown drains inside the Confirm button itself (#108B),
//  mirroring the auto-advance pattern on ResultView.
//

import SwiftUI

struct AnswerConfirmationView: View {
    let isProcessing: Bool
    @Binding var transcribedAnswer: String
    let autoConfirmCountdown: Int
    let autoConfirmEnabled: Bool
    let autoConfirmTotal: Int
    let onConfirm: () -> Void
    let onReRecord: () -> Void
    var onEditingBegan: (() -> Void)? = nil
    var onCancelEditing: (() -> Void)? = nil
    var onCancel: (() -> Void)? = nil
    /// #257 (founder 2026-12-10): "Again" is a living voice button; there is no
    /// listening bar on this sheet. The button carries the listening state
    /// (`QuestionVoiceControls.buttonState`: listening while the command window
    /// is armed, the short mint flash when "again" fires, plain when voice
    /// commands are off).
    var againState: LivingVoiceButtonState = .idle
    /// The no-answer sheet's other two command buttons, the same way.
    var repeatState: LivingVoiceButtonState = .idle
    var nextState: LivingVoiceButtonState = .idle
    /// The one quiet line for what the bar said that no button can ("didn't catch that").
    var voiceNote: QuestionVoiceNote? = nil
    /// Pixel snapshots hold the listening orb still.
    var holdsOrbStill = false
    /// #171 Track I: the MCQ option a spoken answer resolved to, pre-formatted
    /// as "A · Kocka". Shown above the transcript so the driver can check the
    /// match — the field itself holds the option VALUE, which is what gets
    /// graded — and nil on every non-MCQ confirmation.
    var matchedOption: String? = nil
    /// #171 Track D: the quiz is paused — the countdown is gone (the presenter
    /// zeroes it), the listener is down, and the header says so. Pausing itself
    /// moved to the quiz toolbar in #173, so this sheet only REPORTS the state.
    var isPaused: Bool = false
    /// #173 C2: non-nil while the confirmed answer is being graded. The sheet
    /// stays up instead of handing the screen to a full-screen overlay: the
    /// primary button becomes the spinner and every other control goes dead.
    /// It carries the submitted text because `confirmAnswer()` consumes
    /// `transcribedAnswer` the moment it is called.
    var evaluatingAnswer: String? = nil
    /// #185 track B (founder 1.1): the recording came back empty a second time.
    /// The sheet offers Again / Skip and nothing counts down — the question is
    /// skipped only when the driver says so. Skip reuses `onConfirm`: confirming
    /// an empty answer is the backend's skip.
    var noAnswerCaptured: Bool = false
    /// #243.4 (B2): "Repeat question" on that sheet — back to the question,
    /// read again. No button when nil.
    var onRepeatQuestion: (() -> Void)? = nil
    /// #185: the countdown is not running ON PURPOSE (read-back, the mic
    /// coming up, the driver speaking, a spoken "stop") — a countdown of 0
    /// then means "waiting", not "ran out".
    var autoConfirmHeld: Bool = false
    /// #208.6: the player already threw a transcript of this question away,
    /// so the sheet says the answer can be spelled letter by letter.
    var showsSpellingHint: Bool = false

    /// The driver TAPPED the pencil. Read `branch` / `isEditing` instead —
    /// evaluating outranks this, and this flag alone does not know that.
    @State private var editingRequested = false
    @FocusState private var editFocused: Bool

    /// The answer is out of the driver's hands — nothing on the sheet may move it.
    private var isEvaluating: Bool { evaluatingAnswer != nil }

    /// The three mutually exclusive bodies this sheet can show, and their
    /// precedence. Pure and static so the rule is assertable without driving the
    /// `@State` that feeds it.
    enum Branch: Equatable {
        /// A transcript is genuinely still in flight — spinner + Cancel.
        case transcribing
        /// The driver is fixing the transcript by hand.
        case editing
        /// The answer, read-only.
        case transcript
    }

    /// EVALUATING OUTRANKS BOTH, and this is the single place that says so.
    ///
    /// The sheet now outlives the Confirm tap (#173 C2), and `confirmAnswer()`
    /// consumes `transcribedAnswer` synchronously — which breaks the other two
    /// branches in the same way:
    ///  - the presenter's "a transcript is still in flight" test (`.processing`
    ///    + empty field) is true for the whole evaluating window, and its
    ///    spinner would hide the very button the state now lives in while
    ///    offering a Cancel that drops the answer mid-grade;
    ///  - `editingRequested` is `@State` that nothing resets, so a driver who
    ///    fixed their transcript and confirmed kept a LIVE, EMPTY `TextField`
    ///    bound to the string that was just cleared — and typing in it mutated
    ///    the answer being graded.
    static func branch(isProcessing: Bool, isEditing: Bool, isEvaluating: Bool) -> Branch {
        if isEvaluating { return .transcript }
        if isProcessing { return .transcribing }
        return isEditing ? .editing : .transcript
    }

    private var branch: Branch {
        Self.branch(isProcessing: isProcessing, isEditing: editingRequested, isEvaluating: isEvaluating)
    }

    /// The edit affordances follow the branch, never the raw flag — so the
    /// pencil's Cancel twin cannot outlive the confirm either.
    private var isEditing: Bool { branch == .editing }

    /// What the transcript block shows: the submitted text while evaluating,
    /// the live field otherwise.
    private var displayedAnswer: String { evaluatingAnswer ?? transcribedAnswer }

    /// #174 A1: the sheet is a LAYER, not more screen. One constant feeds both
    /// the presentation background and the content ground so they can never
    /// drift apart — and so the "distinct from `bg`" rule is assertable.
    static let surface = Theme.Hangs.Colors.bgSheet

    /// #194 R-Confirm design inputs.
    private enum Metrics {
        /// Edit / cancel-edit chip: a 40pt plate (with the hit area of its row).
        static let chip: CGFloat = 40
        static let glyphSize: CGFloat = 15
        /// The neutral rule beside the answer.
        static let rule: CGFloat = 4
    }
    /// The Repeat button's height: the one on the question card's corner.
    private static let repeatHeight: CGFloat = 32

    var body: some View {
        ZStack {
            Self.surface.ignoresSafeArea()

            VStack(alignment: .leading, spacing: 0) {
                // Precedence lives in `Self.branch(…)` — see it for why
                // evaluating outranks both the transcribing spinner and the
                // edit field.
                if branch == .transcribing {
                    processingBody
                } else {
                    transcriptBody
                }
            }
            .padding(.horizontal, Theme.Hangs.Spacing.xl)
            .padding(.top, 28)
            .padding(.bottom, Theme.Hangs.Spacing.xl)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        }
        // A hairline where the layer starts — the top edge is the only part of
        // an undraggable sheet that can say "something is on top of the quiz".
        .overlay(alignment: .top) {
            Rectangle()
                .fill(Theme.Hangs.Colors.hairline)
                .frame(height: 1)
                .allowsHitTesting(false)
        }
        .presentationDetents([.medium])
        // Founder 2026-09-09: still NO grabber. The sheet cannot be dragged
        // closed, and a handle that does nothing is a lie about the affordance.
        .presentationDragIndicator(.hidden)
        .presentationBackground(Self.surface)
        // #173 decision 4: pause moved to the quiz toolbar, and this sheet is
        // reachable IN a paused state (pausing mid-recording lands here) — so the
        // toolbar behind it must stay tappable or pause would be one-way. Only
        // the half-screen the sheet does not cover becomes interactive; the quiz
        // controls down there refuse to act in `.processing` anyway.
        .presentationBackgroundInteraction(.enabled(upThrough: .medium))
        // Still no swipe-to-dismiss: the sheet is left by an answer decision,
        // never by a stray drag.
        .interactiveDismissDisabled(true)
    }

    // MARK: - Transcript state

    private var transcriptBody: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .center, spacing: 10) {
                // #194 R-Confirm: a quiet caption; the answer below is the content.
                HangsSectionLabel(text: "YOU SAID")
                if isPaused {
                    // Named, not merely implied by a missing countdown: a
                    // vanished chip reads as "auto-confirm off", not "paused".
                    HangsSectionLabel(text: "PAUSED", color: Theme.Hangs.Colors.ink)
                        .padding(.horizontal, 10)
                        .padding(.vertical, Theme.Hangs.Spacing.xxs)
                        .background(Capsule().fill(Theme.Hangs.Colors.neutralSoft))
                        .accessibilityIdentifier("confirmation.paused")
                }
                Spacer()
                if isEditing {
                    Button {
                        cancelEditing()
                    } label: {
                        Image(systemName: "xmark")
                            .font(.hangsBody(Metrics.glyphSize, weight: .semibold))
                            .foregroundColor(Theme.Hangs.Colors.ink)
                            .frame(width: Metrics.chip, height: Metrics.chip)
                            .background(Circle().fill(Theme.Hangs.Colors.bgInset))
                    }
                    .accessibilityLabel(String(localized: "Cancel editing", bundle: .interface, locale: .interface, comment: "Accessibility label for the cancel-editing button on the answer confirmation sheet"))
                    .accessibilityIdentifier("confirmation.editCancel")
                } else {
                    Button {
                        beginEditing()
                    } label: {
                        Image(systemName: "pencil")
                            .font(.hangsBody(Metrics.glyphSize, weight: .semibold))
                            .foregroundColor(Theme.Hangs.Colors.ink)
                            .frame(width: Metrics.chip, height: Metrics.chip)
                            .background(Circle().fill(Theme.Hangs.Colors.bgInset))
                    }
                    .accessibilityLabel(String(localized: "Edit answer", bundle: .interface, locale: .interface, comment: "Accessibility label for the edit-answer button on the answer confirmation sheet"))
                    .accessibilityIdentifier("confirmation.edit")
                    .disabled(isEvaluating)
                    .opacity(isEvaluating ? 0.45 : 1)
                }
            }
            .padding(.bottom, 14)

            if let matchedOption, !isEditing {
                Text(verbatim: matchedOption)
                    .font(.hangsButton)
                    .foregroundColor(Theme.Hangs.Colors.muted)
                    .accessibilityIdentifier("confirmation.matchedOption")
                    .padding(.bottom, 10)
            }

            ScrollView(.vertical, showsIndicators: false) {
                if isEditing {
                    editableTranscript
                } else if isEmptyAnswer {
                    // #171 Track B: nothing was captured. An empty pink rule with
                    // no words reads as a rendering bug, so name the state; the
                    // muted tone marks it as the app's report, not the driver's
                    // words. Confirm here submits "no answer".
                    VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.sm) {
                        HangsQuestionPrompt(
                            text: String(localized: "Nothing heard", bundle: .interface, locale: .interface, comment: "Answer confirmation sheet: shown in place of the transcript when the recording produced no text"),
                            barColor: Theme.Hangs.Colors.track,
                            textFont: .hangsDisplay(32, weight: .black),
                            textColor: Theme.Hangs.Colors.muted,
                            minimumScaleFactor: 0.6
                        )
                        .accessibilityIdentifier("confirmation.noAnswer")

                        noAnswerRepeat
                    }
                } else {
                    HangsQuestionPrompt(
                        text: displayedAnswer,
                        barColor: Theme.Hangs.Colors.track,
                        textFont: .hangsDisplay(32, weight: .black),
                        textColor: Theme.Hangs.Colors.ink,
                        minimumScaleFactor: 0.6
                    )
                    .accessibilityLabel(String(localized: "Your transcribed answer: \(displayedAnswer)", bundle: .interface, locale: .interface, comment: "Accessibility label reading back the user's transcribed answer"))
                    .accessibilityIdentifier("confirmation.answer")
                }
            }
            .frame(maxHeight: .infinity)

            if showsSpellingHint, !isEditing, !isEvaluating {
                AnswerSpellingHint()
                    .padding(.top, Theme.Hangs.Spacing.sm)
            }

            if let voiceNote, !isEditing, !isEvaluating {
                QuestionVoiceNoteLine(note: voiceNote)
                    .padding(.top, Theme.Hangs.Spacing.sm)
                    .transition(.opacity)
            }

            // #208.6 (founder 2026-10-16): Again and Confirm side by side, the
            // same size, Again on the left. Replaces #174 B1's vertical stack;
            // a title that outgrows half the width scales down on one line at
            // every text size (`singleLineTitle`), and nothing moves between
            // the states because the row never re-splits.
            if showsNoAnswerChoice {
                noAnswerChoice
                    .padding(.top, 14)
            } else {
                HStack(spacing: Theme.Hangs.Spacing.xs) {
                    // #174: "Again" — the title IS the voice command (founder
                    // 2026-09-09). #257: it lives like the quiz screen's command
                    // buttons; a secondary on the white sheet, violet like Repeat.
                    againButton(role: .secondary)

                    // #108B: countdown lives inside the CTA (Waze-like drain + "Ns"
                    // chip, pen `R5JfD`) — replaces the old separate countdown bar.
                    HangsPrimaryButton(
                        // #173 C2: the evaluating state IS the button. #185 track F:
                        // "Processing…", the word the question screen's bar and
                        // Stop button say for the same wait.
                        title: isEvaluating ? "Processing…" : "Confirm",
                        icon: isEvaluating ? nil : "checkmark",
                        isLoading: isEvaluating,
                        countdownSecondsRemaining: autoConfirmEnabled && !isEditing && !isEvaluating && autoConfirmCountdown > 0
                            ? autoConfirmCountdown : nil,
                        countdownTotal: autoConfirmTotal,
                        singleLineTitle: true
                    ) {
                        editFocused = false
                        onConfirm()
                    }
                    // #171 Track B: an empty field stays confirmable — it now MEANS
                    // "no answer" and submits as such. Disabling it was what left an
                    // empty recording with no way off the sheet but a re-record.
                    .accessibilityLabel(isEmptyAnswer
                        ? String(localized: "Confirm without an answer", bundle: .interface, locale: .interface, comment: "Accessibility label for the confirm button when the answer field is empty, which submits no answer")
                        : autoConfirmEnabled && autoConfirmCountdown > 0 && !isEditing
                        ? String(localized: "Confirm answer, auto-confirming in \(autoConfirmCountdown) seconds", bundle: .interface, locale: .interface, comment: "Accessibility label for the confirm button while auto-confirm counts down")
                        : String(localized: "Confirm answer", bundle: .interface, locale: .interface, comment: "Accessibility label for the confirm-answer button"))
                    .accessibilityIdentifier("confirmation.confirm")
                }
                .padding(.top, 14)
            }

            // #173 decision 4: the Pause/Continue pill is GONE from this sheet —
            // pause is a toolbar control now, reachable in every quiz state
            // instead of only the one screen that happened to host it.
        }
    }

    /// #185 track B: the second empty recording. Typing an answer (the pencil)
    /// or grading one takes the ordinary layout back.
    private var showsNoAnswerChoice: Bool {
        noAnswerCaptured && !isEditing && !isEvaluating
    }

    /// Again is the primary here — it is the likelier wish after "I didn't
    /// catch that" — and no countdown on either: this sheet never resolves
    /// itself. #208.6: the same row as the transcript's, Again on the left,
    /// Skip in Confirm's place (an empty confirm IS the skip). #257 (founder
    /// 2026-12-11): the row is Again + Next only; Repeat question moved up
    /// under "Nothing heard" (`noAnswerRepeat`).
    private var noAnswerChoice: some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            againButton(role: .primary)

            LivingVoiceButton(
                title: "Next (skip question)",
                role: .secondary,
                hue: .blue,
                state: nextState,
                level: QuestionVoiceControls.commandListeningLevel,
                onCard: true,
                forceStill: holdsOrbStill
            ) {
                editFocused = false
                onConfirm()
            }
            .accessibilityIdentifier("confirmation.skip")
        }
    }

    /// #257 (founder 2026-12-11): the small secondary Repeat of the question
    /// card's corner (same size, hue, style), under the "Nothing heard" heading.
    /// Its spoken command stays live.
    @ViewBuilder private var noAnswerRepeat: some View {
        if let onRepeatQuestion, showsNoAnswerChoice {
            LivingVoiceButton(
                title: "Repeat",
                accessibilityTitle: "Repeat question",
                role: .secondary,
                hue: .violet,
                state: isEvaluating ? .disabled : repeatState,
                level: QuestionVoiceControls.commandListeningLevel,
                onCard: true,
                height: Self.repeatHeight,
                forceStill: holdsOrbStill
            ) {
                editFocused = false
                onRepeatQuestion()
            }
            .accessibilityIdentifier("confirmation.repeatQuestion")
            .fixedSize(horizontal: true, vertical: false)
        }
    }

    private func againButton(role: LivingVoiceButtonRole) -> some View {
        // The no-answer sheet never has a countdown (it reads 0), so the auto-confirm lock does not apply there.
        let locked = (isReRecordLocked && !noAnswerCaptured) || isEvaluating
        return LivingVoiceButton(
            title: "Again",
            role: role,
            hue: role == .primary ? .green : .violet,
            state: locked ? .disabled : againState,
            level: QuestionVoiceControls.commandListeningLevel,
            onCard: true,
            forceStill: holdsOrbStill
        ) {
            editFocused = false
            onReRecord()
        }
        .accessibilityIdentifier("confirmation.reRecord")
        .disabled(locked)
    }

    /// Re-record is locked only while the auto-confirm window has actually
    /// RUN OUT — the submit is firing, and a second recording would race it.
    /// A countdown of 0 also means "paused" (#171 Track D cancels it), and
    /// there nothing is in flight: pause exists so the driver can take their
    /// time, and re-recording is one of the things they take it for. Locking
    /// it there would leave a paused sheet with Confirm as its only exit.
    private var isReRecordLocked: Bool {
        autoConfirmEnabled && autoConfirmCountdown == 0 && !isEditing && !isPaused && !autoConfirmHeld
    }

    /// The field holds nothing to submit — either the recording captured no
    /// text (#171 Track B) or the driver cleared it while editing.
    private var isEmptyAnswer: Bool {
        displayedAnswer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    private var editableTranscript: some View {
        HStack(alignment: .top, spacing: Theme.Hangs.Spacing.xs) {
            RoundedRectangle(cornerRadius: 2, style: .continuous)
                .fill(Theme.Hangs.Colors.track)
                .frame(width: Metrics.rule)
                .frame(maxHeight: .infinity, alignment: .top)
            TextField("", text: $transcribedAnswer, axis: .vertical)
                .font(.hangsDisplay(32, weight: .black))
                .tracking(-1)
                .foregroundColor(Theme.Hangs.Colors.ink)
                .tint(Theme.Hangs.Colors.action)
                .multilineTextAlignment(.leading)
                .frame(maxWidth: .infinity, alignment: .leading)
                .focused($editFocused)
                .submitLabel(.done)
                .onSubmit { editFocused = false }
                .limitLength($transcribedAnswer, to: TextInputLimit.answer)
                .toolbar {
                    ToolbarItemGroup(placement: .keyboard) {
                        Spacer()
                        Button("Done") { editFocused = false }
                            .font(.hangsBody(15, weight: .semibold))
                            .foregroundColor(Theme.Hangs.Colors.action)
                            .accessibilityIdentifier("confirmation.keyboardDone")
                    }
                }
                .accessibilityIdentifier("confirmation.answerField")
        }
        .fixedSize(horizontal: false, vertical: true)
    }

    private func beginEditing() {
        onEditingBegan?()
        editingRequested = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
            editFocused = true
        }
    }

    private func cancelEditing() {
        editFocused = false
        editingRequested = false
        onCancelEditing?()
    }

    // MARK: - Processing state

    private var processingBody: some View {
        VStack(alignment: .leading, spacing: 18) {
            HangsSectionLabel(text: "PROCESSING")

            HStack(alignment: .top, spacing: Theme.Hangs.Spacing.xs) {
                RoundedRectangle(cornerRadius: 2, style: .continuous)
                    .fill(Theme.Hangs.Colors.track)
                    .frame(width: Metrics.rule, height: 56)
                HStack(spacing: 14) {
                    ProgressView()
                        .scaleEffect(1.2)
                        .tint(Theme.Hangs.Colors.ink)
                        .accessibilityHidden(true)
                    Text("Transcribing…")
                        .font(.hangsDisplay(28, weight: .black))
                        .tracking(-1)
                        .foregroundColor(Theme.Hangs.Colors.ink)
                }
                .accessibilityLabel(String(localized: "Processing your answer", bundle: .interface, locale: .interface, comment: "Accessibility label for the processing state on the answer confirmation sheet"))
            }

            Spacer(minLength: 0)

            if let onCancel {
                HangsSecondaryButton(title: "voice.cancel", icon: "xmark") {
                    onCancel()
                }
                .accessibilityLabel(String(localized: "Cancel processing", bundle: .interface, locale: .interface, comment: "Accessibility label for the cancel-processing button"))
                .accessibilityIdentifier("confirmation.cancel")
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

#if DEBUG
    #Preview("Transcript") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Z mumíí."),
            autoConfirmCountdown: 4,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {}
        )
    }

    #Preview("Nothing heard") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant(""),
            autoConfirmCountdown: 3,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {}
        )
    }

    #Preview("Nothing heard twice") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant(""),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            noAnswerCaptured: true,
            onRepeatQuestion: {}
        )
    }

    #Preview("MCQ voice match") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Kocka"),
            autoConfirmCountdown: 4,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            matchedOption: "A · Kocka"
        )
    }

    #Preview("Transcript long") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("The capital of France is Paris and it has been so since the 10th century."),
            autoConfirmCountdown: 3,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {}
        )
    }

    #Preview("Spelling hint") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Parish"),
            autoConfirmCountdown: 4,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            showsSpellingHint: true
        )
    }

    #Preview("Paused") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Z mumíí."),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            isPaused: true
        )
    }

    #Preview("Evaluating") {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant(""),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            evaluatingAnswer: "A · Textured wallpaper"
        )
    }

    #Preview("Processing") {
        AnswerConfirmationView(
            isProcessing: true,
            transcribedAnswer: .constant(""),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            autoConfirmTotal: 5,
            onConfirm: {},
            onReRecord: {},
            onCancel: {}
        )
    }
#endif
