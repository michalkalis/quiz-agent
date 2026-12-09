//
//  HomeView+StartBar.swift
//  Hangs
//
//  Home's bottom bar: Start (or Cancel while a start is in flight), Multiplayer
//  beside it (#257.8). Moved out of HomeView.swift unchanged.
//

import SwiftUI

extension HomeView {
    /// The Start button, Multiplayer beside it (#257.8). #236: in the
    /// family version the line that the adult answers sits above it.
    var bottomBar: some View {
        VStack(spacing: Theme.Hangs.Spacing.xs) {
            if viewModel.isFamilyModeOn {
                Text("You answer, the kids guess along with you.")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityIdentifier("home.family.adultAnswers")
            }
            HomeStartRow(together: offersTogether ? together : nil) { startQuizButton }
            if showsAIDisclosure { HomeAIDisclosure() }
        }
        .animation(reduceMotion ? nil : .snappy(duration: 0.4), value: viewModel.isFamilyModeOn)
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.vertical, Theme.Hangs.Spacing.sm)
    }

    /// #257.8: Multiplayer and the nearby notice leave with "With kids" (#257.9)
    /// and while a start is in flight.
    var offersTogether: Bool {
        TogetherEntry.isOffered(enabled: together != nil, kidsOn: viewModel.isFamilyModeOn)
            && viewModel.quizState != .startingQuiz
    }

    // MARK: - Start Quiz / Cancel (quiz-start in-button loading)

    // While `.startingQuiz` is in flight, the button flips to a still-tappable
    // "Cancel" control (spinner + xmark) instead of `isLoading` (which both
    // spins AND disables — Home now stays on screen during the start, per
    // ContentView routing, so cancelling mid-start must remain reachable).
    @ViewBuilder
    var startQuizButton: some View {
        if viewModel.quizState == .startingQuiz {
            HangsPrimaryButton(
                title: "Cancel",
                icon: "xmark",
                showsSpinner: true
            ) {
                viewModel.cancelQuizStart()
            }
            .accessibilityIdentifier("home.cancelStart")
        } else if viewModel.isFamilyModeOn {
            // #236: the mode is remembered, so Start names it (founder 2026-11-18).
            LivingVoiceButton(
                title: "Start with kids",
                state: viewModel.familyRound == nil ? .disabled : viewModel.homeStartLivingState
            ) {
                viewModel.startFromHome()
            }
            .frame(height: Metrics.startHeight)
            .accessibilityIdentifier("home.startFamily")
        } else {
            // #174 (founder 2026-09-09): "Start" — the title IS the voice command.
            // #257.5: it lives while Home listens for the word, else a plain button.
            LivingVoiceButton(title: "Start", state: viewModel.homeStartLivingState) {
                viewModel.startFromHome()
            }
            .frame(height: Metrics.startHeight)
            .accessibilityIdentifier("home.startQuiz")
        }
    }

    enum Metrics {
        /// The living button's orb fills whatever height it is offered, so Start is given its own.
        static let startHeight: CGFloat = 56
    }
}
