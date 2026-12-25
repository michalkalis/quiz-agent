//
//  RoundEndButtonRow.swift
//  Hangs
//
//  #257 (founder 2026-12-11): the round end's two buttons sit side by side, like
//  the question footer's Answer + Next: the main button takes the room, Home is
//  as wide as its word. Shared by `RoundCompleteView` and `DailyRoundEndView`.
//

import SwiftUI

struct RoundEndButtonRow<Main: View>: View {
    @ObservedObject var viewModel: QuizViewModel
    /// The screen's identifier for the Home button.
    let homeIdentifier: String
    @ViewBuilder var main: () -> Main

    var body: some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            main()
                .frame(maxWidth: .infinity)
            CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
                LivingVoiceButton(
                    title: "Home",
                    role: .secondary,
                    hue: .blue,
                    state: viewModel.endScreenButtonState(for: .home, on: .setEnd),
                    level: level
                ) {
                    viewModel.resetToHome()
                }
                .accessibilityIdentifier(homeIdentifier)
                .fixedSize(horizontal: true, vertical: false)
            }
        }
        // The pair scales together and stops at the size where both words still fit on one line.
        .dynamicTypeSize(...QuestionVoiceFooter.pairTypeCap)
    }
}

/// "Next quiz": the printed title is the button; the word the player says, and so the
/// one shown in quotes while the command is live, is just "next".
struct RoundEndNextButton: View {
    @ObservedObject var viewModel: QuizViewModel
    let action: () -> Void

    var body: some View {
        CommandOrbLevel(meter: viewModel.commandInputLevel) { level in
            LivingVoiceButton(
                title: "Next quiz",
                spokenTitle: "Next (the spoken word at the round end)",
                role: .primary,
                hue: .green,
                state: viewModel.endScreenButtonState(for: .next, on: .setEnd),
                level: level,
                action: action
            )
        }
    }
}
