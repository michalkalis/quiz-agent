//
//  VoiceLimitNotice.swift
//  Hangs
//
//  Free tier split (founder 2026-11-21, D1): this month's free voice answers
//  are used up. Shown once a month on the question where it happened, next
//  to the controls it explains.
//  It never blocks the question: the Plus link is a quiet text link, the
//  question stays answerable by typing or tapping. The spoken twin is
//  `SpokenPrompt.voiceLimitLine` (quiz language); this follows the app one.
//

import SwiftUI

struct VoiceLimitNotice: View {
    /// #256 voice-only limit (founder 2026-12-04): every plan has a voice
    /// limit, so the line drops "free" and the button offers more voice (the
    /// same paywall, which holds Plus and the Voice pack).
    var voiceOnly = false
    let onPlus: () -> Void

    private enum Metrics {
        /// A short line above the controls, the size the old retry line had.
        static let lineSize: CGFloat = 15
    }

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.xxs) {
            line
                .font(.hangsBody(Metrics.lineSize, weight: .semibold))
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("question.voiceLimitNotice")
            if voiceOnly {
                HangsGhostButton(title: "More voice", action: onPlus)
                    .accessibilityIdentifier("question.voiceLimitMoreVoice")
            } else {
                HangsGhostButton(title: "Get Trubbo Plus", action: onPlus)
                    .accessibilityIdentifier("question.voiceLimitPlus")
            }
        }
        .frame(maxWidth: .infinity)
    }

    private var line: Text {
        voiceOnly
            ? Text("Voice answers for this month are used up. Keep playing by tapping or typing.")
            : Text("This month's free voice answers are used up. Keep playing by typing or tapping.")
    }
}
