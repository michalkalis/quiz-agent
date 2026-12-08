//
//  QuestionVoiceViews.swift
//  Hangs
//
//  #257.2: the small pieces the quiz screen draws now that the hint bar is
//  gone: the pink "Listening…" button (tap = end the recording), the calm line
//  for the states a player must know (`QuestionVoiceNote`), and the low
//  progress line that replaced the bar's "Processing…".
//

import SwiftUI

/// The answer button while the mic is open: the existing "Listening…" word in
/// the pink answer-mic hue, its orb following the real input level. Tapping it
/// ends the recording (it replaced the Stop button; a safety net in noise).
/// Observes the level itself, so only this button redraws at the meter's rate.
struct ListeningAnswerButton: View {
    @ObservedObject var level: RecordingInputLevel
    var countdown: Int?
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
            countdown: countdown,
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

/// The answer time as a quiet number, where there is no Answer button to carry
/// it: typing, a silent quiz, and multiple choice.
struct QuestionCountdownLine: View {
    let seconds: Int

    var body: some View {
        Text(verbatim: "\(seconds) s")
            .font(.hangsMono(QuestionVoiceMetrics.countdownSize, weight: .semibold).monospacedDigit())
            .foregroundStyle(Theme.Hangs.Colors.muted)
            .frame(maxWidth: .infinity)
            .accessibilityLabel(Text("\(seconds) seconds left"))
            .accessibilityIdentifier("question.countdown")
    }
}

/// Type sizes of the quiz voice captions, named so the design lint can see them.
private enum QuestionVoiceMetrics {
    static let captionSize: CGFloat = 12
    static let noticeSize: CGFloat = 14
    static let countdownSize: CGFloat = 13
}
