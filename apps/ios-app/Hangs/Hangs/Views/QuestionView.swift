//
//  QuestionView.swift
//  Hangs
//
//  QuestionView redesigned to match Pencil frames b8zObz (MCQ), WCaT6 (TrueFalse),
//  f9csl (Listen/ready), uGhZg (Capture/recording) — issue #52 task 52.10.
//  #83 (G1 unified quiz chrome): both modes share the same top bar (close + settings
//  + progress bar), a muted category + counter meta row above the question, and the
//  think/answer timer strip at the BOTTOM next to the action row.
//  MCQ (#125 Variant A): 2×2 AnswerTile grid, docked answer ListenBar, Skip.
//       Voice: display-font question, Record/Stop | Skip action row.
//

import Combine
import SwiftUI

struct QuestionView: View {
    @ObservedObject var viewModel: QuizViewModel
    /// #155 TestFlight-only rating affordance; nil (the default) = no chip.
    var ratingEntry: QuestionRatingEntry?
    /// #255: the ⋯ menu's "Report question" in every build; nil = no row.
    var reportEntry: QuestionReportEntry?
    /// #176: whether the provenance row (model · language · review badge) under
    /// the question renders. #263 (founder 2026-12-14): Debug builds only, no
    /// longer TestFlight. Injected as a plain Bool (the
    /// `QuestionRatingEntry.isEnabled` pattern) so a test can force either state
    /// without faking a receipt.
    var showsProvenance: Bool = BuildChannel.provenanceRowEnabled()

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.hangsCardMotion) private var cardMotion
    @Environment(\.openURL) private var openURL
    @State private var showEndQuizConfirmation = false
    @State private var showQuizSettings = false
    /// #173: the ⋯ menu's "Rate question" row presents the #155 panel from here
    /// now that the floating chip is gone (it collided with the MCQ category —
    /// the founder's 2026-09-07 report).
    @State private var ratingPresentation: QuestionRatingPresentation?
    @State private var reportPresentation: QuestionReportPresentation?
    @State private var showTextInput = false
    @State private var textAnswer = ""
    /// #125: true while more of the stem sits below the fold — drives the
    /// bottom fade + "SCROLL ↓" overflow cue on the MCQ stem.
    @State private var showScrollCue = false
    /// TF build 53 feedback: a long stem auto-scrolls to its end after a short
    /// beat, so a driver reads the whole question hands-free. One position +
    /// overflow pair serves both stem ScrollViews — MCQ and voice are exclusive
    /// branches, never on screen together.
    @State private var stemScroll = ScrollPosition()
    @State private var stemOverflow: CGFloat = 0
    /// #188 G9: the options' own height, so their scroll region is exactly as
    /// tall as they are while they fit (see `mcqOptions`).
    @State private var optionsHeight: CGFloat = 0
    /// #188 G9: more options below the visible ones — the same cue the stem uses.
    @State private var showOptionsScrollCue = false
    /// #188 G9: the MCQ stem's natural height — its floor grows to it (capped).
    @State private var stemContentHeight: CGFloat = 0
    /// #194: what the card adds around the question (chip row + insets),
    /// measured — it grows with the text size, so it cannot be a constant.
    @State private var stemCardHeight: CGFloat = 0
    @State private var stemRegionHeight: CGFloat = 0
    /// #249.2: the heights of everything on the MCQ screen that is not the stem
    /// card, so the card's floor can leave the options the room they need.
    @State private var mcqBodyHeight: CGFloat = 0
    @State private var provenanceHeight: CGFloat = 0
    @State private var listenRowHeight: CGFloat = 0
    @State private var mcqFooterHeight: CGFloat = 0
    /// #194 B3: bumped once per question to play the card arrival. Starts at
    /// rest, so a first render (and every snapshot) shows the card in place.
    @State private var cardArrival = 0

    private enum Metrics {
        /// The most of the screen the MCQ question may claim before it scrolls:
        /// under half, so the options always keep the larger share.
        static let stemMaxShare: CGFloat = 0.45
        /// #194 canvas: card, bar, options and buttons share one screen edge.
        static let gutter = Theme.Hangs.Spacing.md
        /// #194 canvas: the gap between the stacked blocks of the screen.
        static let blockGap = Theme.Hangs.Spacing.sm
        /// #194 canvas `.ghost`: the empty slot the next card will land in.
        static let ghostDash = StrokeStyle(lineWidth: 1.5, dash: [6, 6])
        /// The canvas question type has a slightly tighter tracking than SF's default.
        static let questionTracking: CGFloat = -0.4
        /// #257.2: the Repeat button on the card is as tall as the category chip row.
        static let repeatHeight: CGFloat = 32
        /// The quick-game note's offset under `topChrome`: the card's top inset
        /// (16) plus the chip row (28, `HangsDeckCard`) plus a gap, so the note
        /// sits just below the category chip.
        static let quickNoteTop: CGFloat = 16 + 28 + Theme.Hangs.Spacing.lg
        /// Canvas type steps used on this screen: body 17, small label 15.
        static let bodySize: CGFloat = 17
        static let captionSize: CGFloat = 15
    }

    @FocusState private var isTextFieldFocused: Bool
    /// #171 Track E: the answer just submitted for THIS question, echoed by the
    /// evaluating overlay. Written at each submit site the screen owns (tapped MCQ
    /// option, confirmed voice transcript, typed answer) and cleared when the next
    /// question arrives, so a skip can never inherit the previous answer's echo.
    @State private var submittedAnswer = ""

    var body: some View {
        ZStack(alignment: .top) {
            Theme.Hangs.Colors.bg.ignoresSafeArea()

            // #122 Variant C: ambient bottom-third wash — teal on a matched
            // command, one amber breath on a content-bearing miss. Behind all
            // content, hit-testing disabled inside the component.
            AmbientGlowWash(phase: viewModel.voiceFeedbackPhase)
                .frame(height: 330)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                .ignoresSafeArea()

            // #125: measure the container height once — SE-class (≤ 700pt tall)
            // degrades the stem floor / type / tile / bar sizes off the height,
            // not the device model.
            GeometryReader { geo in
                let compact = geo.size.height <= 700
                VStack(spacing: 0) {
                    topChrome
                    // #224.8: over the question, not in its layout, so it never
                    // moves the stem or the answers. Founder 2026-12-10: below the
                    // category chip on the card, so chip and progress stay visible.
                    Color.clear.frame(height: 0)
                        .overlay(alignment: .top) {
                            if let note = viewModel.quickSkipNote {
                                QuickSkipNote(
                                    correctAnswer: note,
                                    onDismiss: viewModel.dismissQuickNote
                                )
                                .padding(.top, Metrics.quickNoteTop)
                                .transition(.opacity.combined(with: .move(edge: .top)))
                            } else if viewModel.showsSoundReplacedNote {
                                QuickSkipNote(
                                    message: .soundReplaced,
                                    onDismiss: viewModel.dismissSoundReplacedNote
                                )
                                .padding(.top, Metrics.quickNoteTop)
                                .transition(.opacity.combined(with: .move(edge: .top)))
                            }
                        }
                        .zIndex(1)
                        .animation(.easeInOut(duration: 0.25), value: viewModel.quickSkipNote)
                        .animation(.easeInOut(duration: 0.25), value: viewModel.showsSoundReplacedNote)

                    if viewModel.quizState == .awaitingQuestion {
                        awaitingQuestionBody
                    } else if let question = viewModel.currentQuestion {
                        if question.isMultipleChoice {
                            mcqBody(question: question, compact: compact, height: geo.size.height)
                        } else {
                            voiceBody(question: question, compact: compact)
                        }
                    } else {
                        Spacer()
                        ProgressView().tint(Theme.Hangs.Colors.action)
                        Spacer()
                    }
                }
            }

            // #174 A1: the confirmation sheet keeps `presentationBackgroundInteraction`
            // so the toolbar's pause stays reachable (#173 decision 4) — and that
            // is exactly what switches the system's dimming OFF, which is why the
            // sheet read as more screen rather than a layer over one. Dim the quiz
            // ourselves and pass every touch straight through, so the toolbar
            // underneath keeps working.
            if viewModel.isAnswerSheetPresented {
                Color.black.opacity(0.45)
                    .ignoresSafeArea()
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
                    .accessibilityIdentifier("question.sheetDim")
            }
        }
        // #188 G9: the quiz stops growing at the largest non-accessibility size,
        // so the options and the controls keep a screen to live on. Applied to
        // the screen only — the Settings sheet below is not a quiz screen.
        .dynamicTypeSize(...QuizTypeSize.screenCap)
        // The echo belongs to one question only, and so does an open answer
        // field: a quick-game skip or the end-of-set reveal goes to the next
        // question without leaving this screen (TestFlight build 90).
        .onChange(of: viewModel.currentQuestion?.id) { _, _ in
            submittedAnswer = ""
            showTextInput = false
            textAnswer = ""
            isTextFieldFocused = false
        }
        // #253.1: a quick game sends what is typed when its time runs out.
        // The keyboard opens only from Type, silent quiz included (#253.1:
        // it covered the question when it opened by itself).
        .onChange(of: textAnswer) { _, text in viewModel.noteTypedDraft(text) }
        // The voice paths (confirm sheet, auto-confirm, an edited transcript) all
        // land the final text in `transcribedAnswer` before submitting, and it is
        // cleared on submit — so the last non-empty value IS what was sent.
        // `.task(id:)` rather than `.onChange`: it also runs on the first frame,
        // which is what a screen entered with a transcript already set needs.
        .task(id: viewModel.transcribedAnswer) {
            if !viewModel.transcribedAnswer.isEmpty {
                submittedAnswer = viewModel.transcribedAnswer
            }
        }
        // #173 decision 1: ONE header for every question type, and it is the
        // native toolbar — the two hand-rolled top rows had drifted apart and
        // the TestFlight chips were an absolutely positioned overlay that
        // collided with the MCQ category label at a fixed inset.
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(.hidden, for: .navigationBar)
        // #188 G9 (D9): the same bar the result screen draws.
        .quizToolbar(
            // #208: the toolbar mute writes the persisted preference (see `isAudioMuted`).
            isMuted: viewModel.isAudioMuted,
            isPaused: viewModel.isPaused,
            isPauseEnabled: viewModel.canPauseQuiz || viewModel.isPaused,
            onClose: openEndQuizConfirmation,
            onMute: viewModel.isSilentMode ? nil : { Task { await viewModel.toggleMute() } },
            // #253.1: the quick game has no pause.
            onPause: viewModel.offersPause ? { viewModel.togglePause() } : nil,
            onSettings: openQuizSettings,
            onReportQuestion: reportQuestionAction,
            onFeedback: ratingEntry?.isEnabled == true ? ratingEntry?.openFeedback : nil,
            onRateQuestion: rateQuestionAction
        )
        // #155 (TestFlight/Debug only): rate the question. Rating-only — it
        // never reads an answer or moves the quiz state machine.
        .sheet(item: $ratingPresentation) { presentation in
            QuestionRatingSheet(viewModel: presentation.viewModel)
        }
        // #255: the report sheet holds the question (and a quick game's clock)
        // until it closes, by Send, Cancel or a swipe.
        .sheet(item: $reportPresentation, onDismiss: viewModel.questionReportClosed) { presentation in
            QuestionReportSheet(viewModel: presentation.viewModel)
        }
        // #173 C2: the sheet OUTLIVES the confirm tap — it stays up, showing the
        // evaluating state in its own primary button, until the result lands.
        .sheet(isPresented: confirmationSheetBinding, onDismiss: {
            viewModel.handleAnswerConfirmationDismissed()
        }) {
            AnswerConfirmationView(
                isProcessing: viewModel.isAnswerSheetTranscribing,
                transcribedAnswer: $viewModel.transcribedAnswer,
                autoConfirmCountdown: viewModel.autoConfirmCountdown,
                autoConfirmEnabled: viewModel.settings.autoConfirmEnabled,
                onConfirm: { Task { await viewModel.confirmAnswer() } },
                onReRecord: { viewModel.rerecordAnswer() },
                onEditingBegan: { viewModel.beginEditingTranscript() },
                onCancelEditing: { viewModel.cancelEditingTranscript() },
                onCancel: { viewModel.cancelProcessing() },
                againState: viewModel.sheetAgainState,
                repeatState: viewModel.sheetCommandState(for: .repeatQuestion),
                nextState: viewModel.sheetCommandState(for: .next),
                voiceNote: viewModel.sheetVoiceNote,
                commandLevel: viewModel.commandInputLevel,
                matchedOption: viewModel.matchedVoiceOptionLabel,
                isPaused: viewModel.isPaused,
                evaluatingAnswer: viewModel.isEvaluatingAnswer ? submittedAnswer : nil,
                noAnswerCaptured: viewModel.noAnswerCaptured,
                onRepeatQuestion: { Task { await viewModel.repeatQuestion() } },
                autoConfirmHeld: viewModel.isAutoConfirmHeld,
                showsSpellingHint: viewModel.showsSpellingHint
            )
            // #188 G9: the answer sheet is part of the quiz — same cap.
            .dynamicTypeSize(...QuizTypeSize.screenCap)
        }
        // #240: Settings holds the question while it is open.
        .sheet(isPresented: $showQuizSettings, onDismiss: viewModel.releaseQuestionAfterModal) {
            // #68 resolution: the chip opens the full settings screen, which now
            // contains the Session group (decision 6 Variant A rows). The #86
            // Pencil pass approved the session card on the Settings screen only —
            // no separate in-quiz menu frame exists.
            SettingsView(viewModel: viewModel)
        }
        // #81 / frame w9tOoU: native alert, Continue (cancel) + destructive End Quiz,
        // title only — replaces the bottom confirmationDialog.
        .alert("End Quiz?", isPresented: $showEndQuizConfirmation) {
            Button("Continue", role: .cancel, action: viewModel.releaseQuestionAfterModal)
            // #125: the MCQ screen drops its settings gear, so settings stay
            // reachable through this sheet (both modes share the alert).
            Button("Settings", action: openQuizSettings)
            // Founder 2026-08-03 (Sporcle-style early exit): ending mid-quiz can
            // land on the score screen for the questions answered so far instead
            // of discarding the run.
            Button("End & See Results") {
                Task { await viewModel.endQuizWithResults() }
            }
            Button("End Quiz", role: .destructive) {
                Task { await viewModel.endQuiz() }
            }
        }
        // TF build 90 (founder): the alert holds the question like Settings
        // (#240). The #81 follow-up (2026-07-06) let the countdown run behind
        // it so a modal could not buy thinking time, but the toolbar pause
        // (#173) gives that time anyway, and a countdown running out under
        // "End Quiz?" opened the mic behind the dialog. "Continue" goes on
        // where it stopped; "Settings" hands the hold to the sheet; ending
        // the quiz needs no release.
    }

    // MARK: - Toolbar actions

    /// The ✕: ask before quitting, with the question held meanwhile.
    private func openEndQuizConfirmation() {
        viewModel.holdQuestionForModal()
        showEndQuizConfirmation = true
    }

    /// #240: from the ⋯ menu or the End Quiz alert. The sheet's dismissal
    /// lets the question go on.
    private func openQuizSettings() {
        viewModel.holdQuestionForModal()
        showQuizSettings = true
    }

    /// The #155 gate, unchanged: TestFlight/Debug only, and only with a question
    /// to rate. nil = the row is absent, which is what an App Store build gets.
    private var rateQuestionAction: (() -> Void)? {
        guard let ratingEntry, ratingEntry.isEnabled,
              let questionId = viewModel.currentQuestion?.id
        else { return nil }
        let questionText = viewModel.currentQuestion?.question
        return {
            ratingPresentation = QuestionRatingPresentation(
                viewModel: ratingEntry.makeViewModel(questionId, questionText)
            )
        }
    }

    /// #255: every build, with a question of the player's own quiz on screen.
    private var reportQuestionAction: (() -> Void)? {
        guard let reportEntry, viewModel.currentSession != nil,
              let question = viewModel.currentQuestion
        else { return nil }
        return {
            guard let model = reportEntry.makeViewModel(question.id, question.question, .question) else { return }
            viewModel.questionReportOpened(screen: .question)
            reportPresentation = QuestionReportPresentation(viewModel: model)
        }
    }

    /// Presentation follows `isAnswerSheetPresented`; a swipe-down only clears
    /// `showAnswerConfirmation` (#173 C2).
    private var confirmationSheetBinding: Binding<Bool> {
        Binding(
            get: { viewModel.isAnswerSheetPresented },
            set: { if !$0 { viewModel.showAnswerConfirmation = false } }
        )
    }

    // MARK: - Top chrome (#173 variant A3)

    /// Under the toolbar: segmented 1-based progress over one small mono meta
    /// row. Replaces BOTH the merged MCQ row and the voice `metaRow` — one
    /// header, every question type.
    private var topChrome: some View {
        VStack(spacing: Theme.Hangs.Spacing.xs) {
            // #194: the category is printed on the card chip, so the header is
            // the one-row progress + counter of the canvas.
            HangsQuizProgressHeader(
                current: viewModel.questionScreenNumber,
                total: viewModel.questionScreenTotal,
                // #122: the fill flips teal for the duration of a matched glow.
                tint: viewModel.voiceFeedbackPhase == .matched
                    ? Theme.Hangs.Colors.liveAccent : nil,
                isRecording: isRecording
            )
            .padding(.top, Theme.Hangs.Spacing.xs)

            if let error = viewModel.errorMessage {
                errorBanner(error)
            }
        }
    }

    // MARK: - #182 Waiting for the next pack question

    /// The player caught up with the pack generator. Calm, large, and obviously
    /// not the end of the quiz — a driver must read it at a glance and know the
    /// set continues on its own. No controls: there is nothing to do but wait,
    /// and the toolbar still offers the way out.
    private var awaitingQuestionBody: some View {
        VStack(spacing: Theme.Hangs.Spacing.md) {
            ProgressView()
                .controlSize(.large)
                .tint(Theme.Hangs.Colors.ink)
            Text("Preparing the next question…")
                .font(.hangsTitle)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
            Text("Your pack is still being written. The quiz continues by itself the moment it lands.")
                .font(.hangsBody(Metrics.bodySize))
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(Theme.Hangs.Spacing.xl)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        // #194 Bg-Awaiting: a dashed slot where the next card will land — the
        // set visibly goes on, it is not over.
        .background(
            RoundedRectangle(cornerRadius: Theme.Hangs.Radius.deck, style: .continuous)
                .strokeBorder(Theme.Hangs.Colors.track, style: Metrics.ghostDash)
        )
        .padding(.horizontal, Metrics.gutter)
        .padding(.vertical, Metrics.blockGap)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("question.awaitingQuestion")
    }

    // MARK: - Error banner

    private func errorBanner(_ error: String) -> some View {
        Label(error, systemImage: "exclamationmark.triangle")
            .font(.hangsBody(Metrics.captionSize, weight: .semibold))
            .foregroundStyle(Theme.Hangs.Colors.error)
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.sm)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.cardInner, style: .continuous)
                    .fill(Theme.Hangs.Colors.bgCard)
            )
            .overlay(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.cardInner, style: .continuous)
                    .strokeBorder(Theme.Hangs.Colors.error.opacity(0.35), lineWidth: 1)
            )
            .padding(.horizontal, Metrics.gutter)
            .accessibilityLabel(String(localized: "Error: \(error)", bundle: .interface, locale: .interface, comment: "Accessibility label for the in-quiz error banner"))
            .accessibilityIdentifier("question.errorBanner")
    }

    // MARK: - Tap-to-replay question block

    /// Tap-anywhere-on-question replay (founder, 2026-07-11 — replaces the audio
    /// strip's replay link, #85 Variant B): the whole question block is the replay
    /// control. It calls the timer-free `replayQuestionAudio()` (Decision 2) — never
    /// re-arms the think/answer countdown, and a tap during playback restarts the
    /// question TTS from the top. Disabled when there's nothing to replay (muted or
    /// no question audio URL, #59.5); the question must stay fully readable, so only
    /// the speaker glyph fades, never the text.
    ///
    /// #188 G8: `.plain` dimmed the WHOLE label of the disabled button — the
    /// question went half contrast for the entire read/record/evaluate, near
    /// unreadable in light mode. `QuestionReplayButtonStyle` keeps the label at
    /// full contrast; the glyph alone says whether replay is available.
    private func questionReplayTapTarget(@ViewBuilder content: () -> some View) -> some View {
        Button {
            Task { await viewModel.replayQuestionAudio() }
        } label: {
            content()
                .contentShape(Rectangle())
        }
        .buttonStyle(QuestionReplayButtonStyle())
        .disabled(!viewModel.canReplayAudio)
        .accessibilityHint("Replays the question")
        .accessibilityIdentifier("question.replay")
    }

    /// #257.2 (founder 2026-12-08): "Repeat" is a living voice button at the top
    /// right of the card, next to the question (compact, secondary, purple hue):
    /// it lights while the app listens for the word and fills while it is
    /// recognised. It replaced the round replay glyph; the whole question block
    /// still replays on tap, and that block (not this twin) is what VoiceOver
    /// reads, so the twin stays hidden from it.
    private func repeatButton(for question: Question) -> some View {
        let phase = viewModel.listenPhase(for: question)
        return CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
            LivingVoiceButton(
                title: "Repeat",
                accessibilityTitle: "Repeat question",
                role: .secondary,
                hue: .violet,
                state: viewModel.voiceButtonState(for: .repeatQuestion, phase: phase, isDisabled: !viewModel.canReplayAudio),
                level: level,
                onCard: true,
                height: Metrics.repeatHeight
            ) {
                Task { await viewModel.replayQuestionAudio() }
            }
            .accessibilityIdentifier("question.repeat")
            .fixedSize(horizontal: true, vertical: false)
            .accessibilityHidden(true)
        }
    }

    // MARK: - Question card (#194 "Sklo nad kartami")

    /// #198: the card's colour and chip — the playing pack's own colour, else the category's.
    private func deckIdentity(_ question: Question) -> DeckIdentity {
        DeckIdentity(category: question.category, packId: viewModel.activePackId ?? question.packId)
    }

    /// The question printed on its category card (R-Question / R-MCQ): the chip
    /// names the category, the replay glyph sits top-right. The question block
    /// inside the card's scroll region is the tap-to-replay target (it fills
    /// the region), and the glyph replays too.
    ///
    /// The replay button lives INSIDE the scroll view, never around it: a
    /// scroll view inside a button label drops its content from the
    /// accessibility tree, and `question.text` vanished for XCUITest and
    /// VoiceOver alike (#316 CI).
    private func questionCard(_ question: Question, @ViewBuilder content: @escaping () -> some View) -> some View {
        let identity = deckIdentity(question)
        return HangsDeckCard(
            style: identity.style,
            categoryName: identity.chipName,
            categoryIdentifier: "question.category"
        ) {
            // Silent mode (founder 2026-11-22): nothing is read, so no replay.
            if !viewModel.isSilentMode {
                repeatButton(for: question)
            }
        } content: {
            VStack(spacing: 0) {
                content()
                answerTimeLine
            }
        }
        .hangsCardArrival(trigger: cardArrival)
        // #194 B3: a new question deals a new card. `.task` runs after the first
        // frame, so the card is drawn in place first (snapshots, Reduce Motion).
        .task(id: question.id) {
            guard cardMotion, !reduceMotion else { return }
            cardArrival += 1
        }
    }

    /// What the card's scroll region holds: the question and, for a sound
    /// question, the "Play sound" pill right above its text (#267, founder
    /// 2026-12-26). The pill stays outside the replay button: no button in a button.
    @ViewBuilder private func stemContent(_ question: Question, minHeight: CGFloat = 0) -> some View {
        if question.hasSound {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
                playSound(noteColor: deckIdentity(question).style.text)
                replayableQuestion(question)
            }
            .frame(maxWidth: .infinity, minHeight: minHeight, alignment: .bottomLeading)
        } else {
            replayableQuestion(question, minHeight: minHeight)
        }
    }

    private func playSound(noteColor: Color) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            PlaySoundButton(look: .card, phase: viewModel.soundClipPhase, isEnabled: viewModel.canPlayQuestionSound) {
                Task { await viewModel.playQuestionSound() }
            }
            .accessibilityIdentifier("question.playSound")
            if viewModel.readAloudFailure == .sound {
                ReadAloudFailureNote(
                    text: "Can't play the sound right now.", color: noteColor, identifier: "question.soundFailed"
                )
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// Founder 2026-12-10, "time belongs to the question": the answer time is a
    /// thin line on the bottom edge of the card, in every solo mode. Its slot is
    /// kept while a window is set so the text does not jump when it appears.
    @ViewBuilder private var answerTimeLine: some View {
        if viewModel.reservesAnswerTimeLine {
            let total = viewModel.answerWindowTotal
            QuestionCountdownLine(
                seconds: viewModel.answerWindowRemaining,
                total: total,
                isFrozen: viewModel.isAnswerWindowFrozen
            )
            .id(total)
            .opacity(viewModel.showsAnswerTimeLine ? 1 : 0)
            .padding(.top, Theme.Hangs.Spacing.xs)
        }
    }

    /// The tap-to-replay block: (image +) question text. A container keeps the
    /// text its own accessibility element inside the button — a label that
    /// resolves to one element is folded into the button, identifier and all.
    /// `minHeight` lets the block fill the card's scroll region, so a tap
    /// anywhere on the card body replays; a short question sits at its bottom.
    private func replayableQuestion(_ question: Question, minHeight: CGFloat = 0) -> some View {
        questionReplayTapTarget {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                // #68: image-type question — image above the text, scrolls with
                // it. Text/TTS stays the driving-mode fallback.
                if question.hasImage {
                    ImageQuestionView(question: question)
                }
                questionText(question)
            }
            .accessibilityElement(children: .contain)
            .frame(maxWidth: .infinity, minHeight: minHeight, alignment: .bottomLeading)
        }
    }

    /// The question in the card's type: the canvas title size, bold, in the
    /// card's own text colour (set by `HangsDeckCard`).
    private func questionText(_ question: Question) -> some View {
        Text(question.question)
            .font(.hangsTitle)
            .tracking(Metrics.questionTracking)
            .minimumScaleFactor(0.7)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            // #188 G9 (D11): display type is already large; past this size it
            // only pushed the question under the scroll cue and starved the options.
            .dynamicTypeSize(...QuizTypeSize.questionCap)
            .accessibilityIdentifier("question.text")
    }

    // MARK: - MCQ body (#125 Variant A "Answer Grid")

    /// The #125 answer-reveal gate is GONE (founder reversed the 2026-07-28
    /// hide-until-the-timer decision on 2026-07-29, #132): on MCQ the driver must
    /// see the options while thinking, so the grid renders from the first frame.
    /// The answer `ListenBar` is NOT part of that reversal — it still claims the
    /// mic is live, so it stays gated on `.recording`.
    private func mcqBody(question: Question, compact: Bool, height: CGFloat) -> some View {
        VStack(spacing: 0) {
            // Merged top row (close + category + counter) lives in `topChrome`
            // now; the MCQ body starts at the stem.
            mcqStem(question: question, compact: compact, screenHeight: height)

            // #176: model · language · review badge, TF/Debug only, under the card.
            QuestionProvenanceRow(
                question: question,
                isEnabled: showsProvenance,
                horizontalPadding: Metrics.gutter
            )
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { provenanceHeight = $0 }

            // #173 B1 (founder pick): the listening banner sits ABOVE the option
            // grid, directly under the stem — where the eye already is when the
            // countdown starts. Below the grid it was reliably missed (the
            // 2026-09-07 report), and it is the one element that tells the driver
            // the mic is about to open.
            // 2026-11-21: once a month, the voice answers are used up; the
            // options below stay tappable.
            if viewModel.showsVoiceLimitNotice {
                VoiceLimitNotice(voiceOnly: viewModel.usesVoiceOnlyLimit, onPlus: viewModel.openPaywallFromVoiceLimitNotice)
                    .padding(.horizontal, Metrics.gutter)
                    .padding(.top, Metrics.blockGap)
                    .transition(.opacity)
            }
            mcqStatusLine(question: question)

            mcqOptions(question: question, compact: compact)

            // #188 G9: the "more options below" label gets its own row, so it
            // never sits on option text; the list edge keeps only the fade.
            if showOptionsScrollCue {
                scrollCueLabel
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .padding(.trailing, Metrics.gutter)
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .padding(.top, Theme.Hangs.Spacing.xxs)
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
                    .transition(.opacity)
            }

            #if DEBUG
                Text(viewModel.quizState.label)
                    .frame(width: 0, height: 0)
                    .accessibilityIdentifier("question.state")
            #endif

            // #179 finding 10: the footer stays PINNED to the bottom edge — four
            // long options once grew past the screen and carried "Skip question"
            // off with them, the driver's only escape hatch. #188 G9: it is the
            // last row of this stack, no longer a bottom inset. The options scroll
            // now, so nothing can push it away; and as an inset it let the
            // options' scroll view run underneath it, where the chip covered the
            // last option (founder screenshot, large text). A row never overlaps.
            mcqFooter(question: question, compact: compact)
                .fixedSize(horizontal: false, vertical: true)
                .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { mcqFooterHeight = $0 }
        }
        .frame(maxHeight: .infinity)
        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { mcqBodyHeight = $0 }
    }

    /// #188 G9 (founder screenshot, xxxLarge): the options are sized to their
    /// content and never squeezed. A plain VStack slot was proposed less height
    /// than four 3–4 line rows need once text was enlarged, and the rows drew
    /// over each other. Now the options sit in their own scroll region that is
    /// exactly as tall as they are, and takes layout priority over the stem, so
    /// the stem keeps only its legibility floor (`mcqStem`) and, past that, the
    /// options scroll instead of overlapping. At default text nothing changes:
    /// the region fits, so it neither scrolls nor bounces.
    private func mcqOptions(question: Question, compact: Bool) -> some View {
        ScrollView(.vertical) {
            MCQOptionPicker(
                options: question.sortedAnswerOptions,
                labels: question.optionLabels,
                onSelect: { key, value in
                    submittedAnswer = value
                    Task { await viewModel.submitMCQAnswer(key: key, value: value) }
                },
                externalSelectedKey: $viewModel.mcqVoiceMatchedKey,
                compact: compact,
                // #174: a tapped option evaluates IN the tile it was tapped on.
                isSubmitting: viewModel.isQuestionScreenBusy
            )
        }
        .scrollBounceBehavior(.basedOnSize)
        // #188 G9 (founder screenshot): at large text option D sat wholly below
        // the fold with nothing saying it existed. The native indicator stays
        // visible and flashes on arrival, and the stem's own overflow cue (fade
        // over the last visible row + "SCROLL ↓") marks that more follow.
        .scrollIndicators(.visible)
        .scrollIndicatorsFlash(onAppear: true)
        // Content height depends on the width only, never on this frame, so
        // feeding it back cannot loop.
        .onScrollGeometryChange(for: CGFloat.self) { $0.contentSize.height } action: { _, height in
            optionsHeight = height
        }
        .onScrollGeometryChange(for: Bool.self) { g in
            g.contentOffset.y + g.containerSize.height < g.contentSize.height - 1
        } action: { _, more in
            showOptionsScrollCue = more
        }
        .overlay(alignment: .bottom) {
            if showOptionsScrollCue {
                scrollFade(Theme.Hangs.Colors.bg)
            }
        }
        .frame(maxHeight: optionsHeight > 0 ? optionsHeight : nil)
        .padding(.top, Metrics.blockGap)
        // Outermost on purpose: VStack reads the priority of its direct child.
        .layoutPriority(1)
    }

    /// The pinned MCQ footer: the feedback sweep strip and the skip chip.
    private func mcqFooter(question: Question, compact: Bool) -> some View {
        VStack(spacing: 0) {
            // #122: light sweep strip — always reserves its 4 pt so the chip
            // below never shifts; glows only during a feedback phase.
            // Not drawn while the answer is recorded; the 4 pt stay (#257, 2026-12-10).
            GlowSweepLine(phase: viewModel.voiceFeedbackPhase)
                .opacity(isRecording ? 0 : 1)
                .padding(.horizontal, Metrics.gutter)
                .padding(.top, Theme.Hangs.Spacing.xs)

            // Founder 2026-08-03: skip is a secondary escape hatch, not the
            // screen's CTA — a compact centered chip (voice footer's skip
            // styling), no longer a full-width bar competing with the options.
            // #174: it STAYS on screen while evaluating (disabled) — the chip is
            // where a skip in flight shows its own spinner now.
            mcqSkipChip(question: question, compact: compact)
                .padding(.top, compact ? 8 : 12)
                .padding(.bottom, compact ? 10 : 16)
        }
    }

    /// #257.2 (founder 2026-12-08): the listening bar is gone. What stays between
    /// the stem and the options is one calm line: what the player must know when
    /// commands do not work (`QuestionVoiceNote`), the low progress line while an
    /// answer is graded or a skip loads, or the think time (multiple choice has
    /// no Answer button to carry it). It takes no room while it has nothing to say.
    ///
    /// #249.2 (founder, 2026-11-26): it never reserves an empty slot, so the
    /// options do not move when it comes and goes; the stem card above them is
    /// the flexible part.
    private func mcqStatusLine(question: Question) -> some View {
        let phase = viewModel.listenPhase(for: question)
        // Recording: the only strip is the answer-time line on the card (#257, 2026-12-10).
        let note = (viewModel.isSilentMode || isRecording) ? nil : viewModel.questionVoiceNote(phase: phase)
        let showsLine = note != nil
        return ZStack {
            if let note {
                QuestionVoiceNoteLine(note: note, onTurnOn: turnOnCommands, onOpenSettings: openSystemSettings)
                    .transition(.opacity)
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.horizontal, Metrics.gutter)
        .padding(.top, showsLine ? Metrics.blockGap : 0)
        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { listenRowHeight = $0 }
        .animation(.easeInOut(duration: 0.25), value: showsLine)
        .animation(.easeInOut(duration: 0.25), value: note)
    }

    /// #237: the listen bar's "Turn on" / "Settings".
    private func turnOnCommands() {
        Task { await viewModel.turnOnVoiceCommandsFromListenBar() }
    }

    private func openSystemSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
    }

    /// #257.2: the MCQ footer row: "Answer" + "Next" word buttons (the voice
    /// commands that open the mic and skip; no Answer in a silent quiz or while
    /// the voice answers are used up); while the answer mic is open the pink
    /// "Listening…" button (tap = end the recording) is alone on the row. Next is disabled
    /// while an answer is evaluated; a skip in flight shows the progress line.
    private func mcqSkipChip(question: Question, compact: Bool) -> some View {
        // The same row height as the open question's voice row (`QuestionVoiceFooter`).
        let height = compact ? QuestionSkipButton.compactRowHeight : QuestionSkipButton.rowHeight
        let phase = viewModel.listenPhase(for: question)
        return HStack(spacing: Theme.Hangs.Spacing.xs) {
            // Founder 2026-12-11: Answer + Next like the open question's row
            // (no Type: the options are tapped). Recording: the bar alone.
            if viewModel.offersCommand(.answer, on: .question) || isRecording {
                QuestionAnswerButton(
                    viewModel: viewModel,
                    phase: phase,
                    height: height,
                    hint: isRecording ? viewModel.questionVoiceNote(phase: phase) : nil
                )
            }
            // The command button is not drawn while recording (#257, 2026-12-10).
            if !isRecording {
                CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
                    LivingVoiceButton(
                        title: "Next (skip question)",
                        role: .secondary,
                        hue: .blue,
                        state: viewModel.voiceButtonState(for: .next, phase: phase, isDisabled: viewModel.isQuestionScreenBusy),
                        level: level,
                        height: height,
                        // #263: with no Answer button on the row, Next carries the spinner.
                        busyLabel: viewModel.offersCommand(.answer, on: .question) ? nil : viewModel.quizState.busyLabel
                    ) {
                        Task { await viewModel.skipQuestion() }
                    }
                    .accessibilityIdentifier("question.skip")
                    .fixedSize(horizontal: true, vertical: false)
                }
            }
        }
        .padding(.horizontal, Metrics.gutter)
    }

    // MARK: - MCQ stem (floor + overflow affordance — #125 Variant A)

    /// The stem scroll region: the flexible child of `mcqBody`, so it still takes
    /// every point the options and the pinned footer leave over — but no longer
    /// more. Anything past its height scrolls behind a VISIBLE overflow
    /// affordance — a bottom fade, a "SCROLL ↓" cue, and the native indicator — so
    /// a long stem reads as scrollable, never clipped. The `GeometryReader` +
    /// `minHeight` keeps it from being squeezed to near-zero by the option cards
    /// below (54.2's failure mode).
    ///
    /// #179 finding 10: that floor was 360 (300 on SE-class) — a demand the stem
    /// made of the screen, which four 2–3 line options could not satisfy, so the
    /// footer went off the bottom instead. It is a floor for legibility now, low
    /// enough that the options and the skip chip always fit above it.
    ///
    /// #188 G9 (founder review): at the raised text-size cap the question no
    /// longer fit that floor and slid under the scroll cue while the options
    /// took the screen. The floor now grows to the question's own height, up to
    /// `Metrics.stemMaxShare` of the screen — the whole question stays in view,
    /// and the options scroll behind their cue instead.
    private func mcqStem(question: Question, compact: Bool, screenHeight: CGFloat) -> some View {
        let baseFloor: CGFloat = compact ? 160 : 200
        // #194: the floor is the CARD's, so it counts the card's own chrome
        // (chip row + insets) on top of the question it has to show.
        let chrome = max(0, stemCardHeight - stemRegionHeight)
        let natural = stemContentHeight + chrome
        // #249.2: and never more than what is left once the options (all four,
        // when they fit), the strip and the footer have their room. A long
        // question scrolls inside its card; the options never have to.
        var share = min(natural, screenHeight * Metrics.stemMaxShare)
        if mcqBodyHeight > 0, optionsHeight > 0 {
            let others = Metrics.blockGap + provenanceHeight + listenRowHeight
                + optionsHeight + Metrics.blockGap + mcqFooterHeight
            let budget = mcqBodyHeight - others
            // Only when that really lets all options in. At large text they
            // cannot fit anyway, and the whole question stays in view (#188 G9).
            if budget >= baseFloor { share = min(share, budget) }
        }
        let floor = max(baseFloor, share)
        let fill = deckIdentity(question).style
        return questionCard(question) {
            GeometryReader { geo in
                ScrollView(.vertical) {
                    stemContent(question)
                        // The stem's NATURAL height, measured before the
                        // min-height frame below — measuring after it would feed
                        // the floor back into itself.
                        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { stemContentHeight = $0 }
                        // Canvas: a short question sits at the bottom of its card.
                        .frame(minHeight: geo.size.height, alignment: .bottomLeading)
                }
                .scrollIndicators(.visible)
                .scrollPosition($stemScroll)
                .onScrollGeometryChange(for: Bool.self) { g in
                    // Is there more stem below the fold? (taller than the
                    // viewport AND not scrolled to the end.)
                    g.contentOffset.y + g.containerSize.height < g.contentSize.height - 1
                } action: { _, more in
                    showScrollCue = more
                }
                .onScrollGeometryChange(for: CGFloat.self) { g in
                    max(0, g.contentSize.height - g.containerSize.height)
                } action: { _, overflow in
                    stemOverflow = overflow
                }
                .task(id: question.id) {
                    await autoScrollStemIfNeeded()
                }
                .overlay(alignment: .bottom) {
                    if showScrollCue {
                        stemOverflowCue(on: fill)
                    }
                }
            }
            // The region's height only depends on the card's, never on the
            // question, so card − region is the chrome and cannot loop.
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { stemRegionHeight = $0 }
        }
        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { stemCardHeight = $0 }
        .frame(minHeight: floor)
        .padding(.horizontal, Metrics.gutter)
        .padding(.top, Metrics.blockGap)
    }

    /// Drift a too-tall stem to its end at reading pace after a short beat
    /// (TF build 53 feedback: "the question text could auto-scroll"). A user
    /// drag interrupts the animation, so manual reading always wins.
    private func autoScrollStemIfNeeded() async {
        stemScroll.scrollTo(edge: .top)
        guard !reduceMotion else { return }
        try? await Task.sleep(for: QuestionStemAutoScroll.readingBeat)
        guard !Task.isCancelled, stemOverflow > 0 else { return }
        withAnimation(.linear(duration: QuestionStemAutoScroll.driftDuration(overflow: stemOverflow))) {
            stemScroll.scrollTo(edge: .bottom)
        }
    }

    /// Bottom fade + a small mono "SCROLL ↓" cue — the visible overflow
    /// affordance of the stem, and since #188 G9 of the options too.
    /// a11y-hidden (peripheral cue), never blocks taps.
    private func stemOverflowCue(on style: Theme.Hangs.Category.Style) -> some View {
        ZStack(alignment: .bottomTrailing) {
            scrollFade(style.fill)
            scrollCueLabel
                .foregroundStyle(style.text)
                .padding(.bottom, Theme.Hangs.Spacing.xxs)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .transition(.opacity)
    }

    /// The bottom fade of a region with more content below, into `color`.
    private func scrollFade(_ color: Color) -> some View {
        LinearGradient(
            colors: [color.opacity(0), color],
            startPoint: .top,
            endPoint: .bottom
        )
        .frame(height: 56)
        .frame(maxWidth: .infinity)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// "SCROLL ↓" in the app language; the caller sets its colour.
    private var scrollCueLabel: some View {
        HStack(spacing: 5) {
            Text("SCROLL")
                .font(.hangsMono(9, weight: .medium))
                .tracking(1.4)
                .textCase(.uppercase)
            Image(systemName: "arrow.down")
                .font(.system(size: 10, weight: .semibold))
        }
    }

    // MARK: - Voice body (frames f9csl / uGhZg)

    private func voiceBody(question: Question, compact: Bool) -> some View {
        VStack(spacing: 0) {
            // #194 R-Question: the question is printed on its category card,
            // which takes every point the pinned controls leave. Only the card's
            // content scrolls, so a long Slovak question can never push the
            // controls off-screen (54.2).
            questionCard(question) {
                GeometryReader { geo in
                    ScrollView(.vertical, showsIndicators: false) {
                        stemContent(question, minHeight: geo.size.height)
                    }
                    .scrollPosition($stemScroll)
                    .onScrollGeometryChange(for: CGFloat.self) { g in
                        max(0, g.contentSize.height - g.containerSize.height)
                    } action: { _, overflow in
                        stemOverflow = overflow
                    }
                    .task(id: question.id) {
                        await autoScrollStemIfNeeded()
                    }
                }
            }
            .padding(.horizontal, Metrics.gutter)
            .padding(.top, Metrics.blockGap)

            // #176: model · language · review badge, TF/Debug only. Under the
            // card, not on it: its dev colours are not made for a category fill.
            QuestionProvenanceRow(
                question: question,
                isEnabled: showsProvenance,
                horizontalPadding: Metrics.gutter
            )

            // Pinned controls below the card — the #131 footer.
            VStack(spacing: Metrics.blockGap) {
                // #131 Track B: the voice countdown lives in the Record/Stop
                // button. #173: the mute strip is gone — mute is a toolbar
                // control now, on one fixed spot in every state.
                // #174: the footer stays up while evaluating or skipping — its
                // own controls carry the loading state (founder: loading lives IN
                // the control that triggered it, never in an overlay).
                QuestionVoiceFooter(
                    viewModel: viewModel,
                    showTextInput: $showTextInput,
                    textAnswer: $textAnswer,
                    submittedAnswer: $submittedAnswer,
                    isTextFieldFocused: $isTextFieldFocused,
                    compact: compact
                )
            }
            .padding(.top, Metrics.blockGap)
            .padding(.bottom, Theme.Hangs.Spacing.md)

            #if DEBUG
                Text(viewModel.quizState.label)
                    .frame(width: 0, height: 0)
                    .accessibilityIdentifier("question.state")
            #endif
        }
        .frame(maxHeight: .infinity)
    }

    // MARK: - Derived

    private var isRecording: Bool { viewModel.quizState == .recording }

    private var isSkipping: Bool { viewModel.quizState == .skipping }
}

/// #188 G8: the tap-to-replay question block. Unlike `.plain`, it does NOT dim a
/// disabled label — the label is the question itself, and it must read at full
/// contrast in every state. Pressed feedback stays (only an enabled button can
/// be pressed); availability is shown by the Repeat button's disabled look alone.
struct QuestionReplayButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .opacity(configuration.isPressed ? 0.6 : 1)
    }
}

#if DEBUG
    #Preview {
        QuestionView(viewModel: QuizViewModel.preview)
    }
#endif
