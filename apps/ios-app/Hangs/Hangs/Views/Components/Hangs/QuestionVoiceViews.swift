//
//  QuestionVoiceViews.swift
//  Hangs
//
//  #257.2: the small pieces the quiz screen draws now that the hint bar is
//  gone: the pink "Listening…" button (tap = end the recording), the calm line
//  for the states a player must know (`QuestionVoiceNote`), the low progress
//  line that replaced the bar's "Processing…", and the answer-time line on the
//  question card.
//

import SwiftUI

/// The answer button while the mic is open: the existing "Listening…" word in
/// the pink answer-mic hue, its orb following the real input level. Tapping it
/// ends the recording (it replaced the Stop button; a safety net in noise).
/// Observes the level itself, so only this button redraws at the meter's rate.
struct ListeningAnswerButton: View {
    @ObservedObject var level: RecordingInputLevel
    var height: CGFloat = 56
    let action: () -> Void

    var body: some View {
        // a11y-id: call-site (the owner sets question.stop)
        LivingVoiceButton(
            title: "Listening…",
            role: .primary,
            hue: .pink,
            state: .listening,
            level: level.level,
            height: height,
            showsSpeakingCue: false,
            action: action
        )
    }
}

/// One quiet line under the question card: what the player must know when voice
/// commands do not work, with the control that fixes it where there is one.
/// The strings are the ones the listening bar used.
struct QuestionVoiceNoteLine: View {
    let note: QuestionVoiceNote
    var onTurnOn: (() -> Void)?
    var onOpenSettings: (() -> Void)?

    var body: some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            text
                .font(.hangsMono(QuestionVoiceMetrics.captionSize, weight: .medium))
                .foregroundStyle(isWarning ? Theme.Hangs.Colors.warning : Theme.Hangs.Colors.muted)
                .lineLimit(2)
                .minimumScaleFactor(0.8)
                .frame(maxWidth: .infinity, alignment: .leading)
                .accessibilityIdentifier("question.voiceNote")
            control
        }
        .frame(minHeight: 28)
    }

    private var isWarning: Bool {
        switch note {
        case .didNotCatch, .answerDidNotCatch, .micOff: true
        case .commandsOff, .preparing, .speechOff, .spelling: false
        }
    }

    private var text: Text {
        switch note {
        case .commandsOff: Text("Commands are off")
        case .preparing: Text("Preparing commands…")
        case .speechOff: Text("Speech recognition is off")
        case .micOff: Text("Microphone is off for Trubbo")
        case .didNotCatch, .answerDidNotCatch: Text("Didn't catch that")
        case .spelling:
            Text(
                "Or spell it: P, A, R, I, S",
                comment: "Under 'Listening…' after the player rejected a transcript: the answer can be spoken letter by letter. Short, it shares one line with the countdown. The example spells Paris as it is written in this language."
            )
        }
    }

    @ViewBuilder private var control: some View {
        switch note.action {
        case .turnOn:
            fixButton("Turn on", icon: nil, action: onTurnOn)
                .accessibilityIdentifier("listen-bar.enableCommands")
        case .openSettings:
            fixButton("Settings", icon: "gearshape.fill", action: onOpenSettings)
                .accessibilityIdentifier(note == .micOff ? "listen-bar.openMicSettings" : "listen-bar.openSettings")
        case .spinner:
            ProgressView()
                .controlSize(.small)
                .accessibilityHidden(true)
                .accessibilityIdentifier("listen-bar.preparingCommands")
        case nil:
            EmptyView()
        }
    }

    private func fixButton(_ title: LocalizedStringKey, icon: String?, action: (() -> Void)?) -> some View {
        // a11y-id: call-site
        Button {
            action?()
        } label: {
            HStack(spacing: Theme.Hangs.Spacing.xxs) {
                if let icon { Image(systemName: icon).accessibilityHidden(true) }
                Text(title)
            }
            .font(.hangsBody(QuestionVoiceMetrics.noticeSize, weight: .semibold))
            .foregroundStyle(Theme.Hangs.Colors.textOnAction)
            .lineLimit(1)
            .fixedSize()
            .padding(.horizontal, Theme.Hangs.Spacing.sm)
            // The HIG tap height, drawn as a slimmer pill so the line stays calm.
            .frame(minHeight: 44)
            .background(Capsule().fill(Theme.Hangs.Colors.action).frame(height: 32))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

/// "Evaluating" as a low, quiet progress line: no bar, no words on screen.
/// VoiceOver still hears what is happening.
struct QuestionProgressLine: View {
    /// What the app is doing, for VoiceOver only: "Processing…" or "Skipping the question".
    let label: LocalizedStringKey

    var body: some View {
        ProgressView()
            .progressViewStyle(.linear)
            .tint(Theme.Hangs.Colors.muted)
            .frame(height: 3)
            .padding(.vertical, Theme.Hangs.Spacing.xxs)
            .accessibilityLabel(Text(label))
            .accessibilityIdentifier("question.processingIndicator")
    }
}

/// Founder 2026-12-10, "time belongs to the question": the answer time as a thin
/// line on the bottom edge of the question card. It is full when the window
/// starts and drains right to left to empty at zero; the seconds stand beside
/// it. Drawn in the card's own text colour, so it reads on every category card.
/// The same line serves typing, a silent quiz and multiple choice.
struct QuestionCountdownLine: View {
    let seconds: Int
    let total: Int
    /// Paused, or held for typing: the line stands still.
    var isFrozen = false

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// False for the first frame of a window, so it is drawn full before it drains.
    @State private var drains = false

    /// What the line shows and how it moves, for the current second.
    struct Model: Equatable {
        let seconds: Int
        let total: Int
        var isFrozen = false
        var reduceMotion = false

        /// Share of the window left as the second begins: 1 = full, 0 = empty.
        /// nil = no window (an untimed game), no line.
        var restFraction: Double? {
            guard total > 0 else { return nil }
            return min(1, max(0, Double(seconds) / Double(total)))
        }

        /// Where the line is heading during this second: the next whole second
        /// (so it keeps draining between the once-a-second ticks), or where it
        /// stands when paused. Reduce Motion steps once a second instead.
        var targetFraction: Double? {
            guard let rest = restFraction else { return nil }
            if isFrozen || reduceMotion { return rest }
            return min(1, max(0, Double(seconds - 1) / Double(total)))
        }

        /// A linear second, so the drain is steady; none when it must stand or step.
        var animation: Animation? {
            isFrozen || reduceMotion ? nil : .linear(duration: 1)
        }
    }

    private var model: Model {
        Model(seconds: seconds, total: total, isFrozen: isFrozen, reduceMotion: reduceMotion)
    }

    var body: some View {
        HStack(spacing: QuestionVoiceMetrics.lineGap) {
            GeometryReader { geo in
                let shown = drains ? model.targetFraction ?? 0 : model.restFraction ?? 0
                ZStack(alignment: .leading) {
                    Capsule().fill(.foreground.opacity(QuestionVoiceMetrics.trackOpacity))
                    Capsule().fill(.foreground)
                        .frame(width: geo.size.width * shown)
                }
                .animation(model.animation, value: shown)
            }
            .frame(height: QuestionVoiceMetrics.lineHeight)
            Text(verbatim: "\(seconds) s")
                .font(.system(.footnote, weight: .semibold).monospacedDigit())
                .frame(minWidth: QuestionVoiceMetrics.secondsWidth, alignment: .trailing)
        }
        .onAppear { drains = true }
        // Accessible equivalent of the line: the remaining seconds, read on focus, never announced each second.
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text("\(seconds) seconds left"))
        .accessibilityIdentifier("question.countdown")
    }
}

/// Type sizes of the quiz voice captions, named so the design lint can see them.
private enum QuestionVoiceMetrics {
    static let captionSize: CGFloat = 12
    static let noticeSize: CGFloat = 14
    /// The answer-time line on the question card (approved mockup, 2026-12-10).
    static let lineHeight: CGFloat = 5
    static let lineGap: CGFloat = 10
    static let secondsWidth: CGFloat = 30
    static let trackOpacity = 0.22
}
