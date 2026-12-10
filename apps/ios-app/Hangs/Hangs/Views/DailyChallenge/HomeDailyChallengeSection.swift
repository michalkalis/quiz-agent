//
//  HomeDailyChallengeSection.swift
//  Hangs
//
//  #205.4: the daily challenge at the top of Home, shown only while the
//  server switch is on. #253 (founder 2026-12-01): one compact row so Home
//  stays calm. Not played: the title, the reward
//  promise and a small play pill. Played: "done" (no date) with the days played
//  beside it, the day's marks, the score and a chevron; the whole row opens
//  the daily round end. The state is fetched again every time Home appears.
//  A failed fetch shows the row to play (the start retries).
//

import SwiftUI

struct HomeDailyChallengeSection: View {
    @ObservedObject var appConfig: AppConfigStore
    @ObservedObject var viewModel: DailyChallengeViewModel
    /// The quiz language: the challenge is per language.
    let language: String
    /// A daily start is in flight: the pill spins.
    let isStarting: Bool
    /// Any start is in flight: the controls wait.
    let isStartDisabled: Bool
    /// #256 voice-only limit: the reward is extra voice answers today.
    var voiceOnly = false
    /// Play the day's challenge, or (played) open its result.
    let onPlay: (DailyChallengeDay) -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// What is drawn. It follows the model through `withAnimation`, so the card
    /// appearing or growing after the fetch moves the rows around it smoothly
    /// (an implicit animation on the card alone would let them jump).
    @State private var shown: Shown?

    struct Shown: Equatable {
        var enabled: Bool
        var card: DailyChallengeViewModel.Card
        var bonus: Int?
        var daysPlayed: Int?

        /// Nothing while the switch is off: the observer is gone with the
        /// hidden card, so a kept disabled snapshot would never be replaced.
        var retained: Shown? { enabled ? self : nil }
    }

    private var current: Shown {
        Shown(
            enabled: appConfig.config.dailyChallengeEnabled,
            card: viewModel.card,
            bonus: viewModel.bonusPromise,
            daysPlayed: viewModel.daysPlayed
        )
    }

    private enum Metrics {
        /// The compact pill, a little under the 44 pt row it sits in.
        static let pillHeight: CGFloat = 36
        /// The marks as small tiles beside the score.
        static let tileHeight: CGFloat = 24
        static let tilesWidth: CGFloat = 148
        static let cardPadding = EdgeInsets(
            top: Theme.Hangs.Spacing.md,
            leading: Theme.Hangs.Spacing.md,
            bottom: Theme.Hangs.Spacing.md,
            trailing: Theme.Hangs.Spacing.md
        )
    }

    private func bonusPromiseText(_ bonus: Int) -> Text {
        voiceOnly
            ? Text("Finish it and get \(bonus) extra voice answers today.")
            : Text("Finish it and play \(bonus) extra questions today.")
    }

    var body: some View {
        let shown = shown ?? current
        Group {
            if shown.enabled {
                content(shown)
                    .transition(reduceMotion ? .identity : .opacity)
                    .accessibilityElement(children: .contain)
                    .accessibilityIdentifier("home.daily")
                    .task(id: language) { await viewModel.refreshToday(language: language) }
            }
        }
        .onChange(of: current, initial: true) { _, new in
            withAnimation(reduceMotion || self.shown == nil ? nil : .snappy(duration: 0.4)) { self.shown = new.retained }
        }
    }

    @ViewBuilder private func content(_ shown: Shown) -> some View {
        switch shown.card {
        case .notPlayed:
            HangsCard(padding: Metrics.cardPadding) {
                HStack(spacing: Theme.Hangs.Spacing.sm) {
                    VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                        title("Daily challenge")
                        // Subscribers and an older server have no reward: the title alone.
                        if let bonus = shown.bonus {
                            bonusPromiseText(bonus)
                                .font(.hangsCaption)
                                .foregroundStyle(Theme.Hangs.Colors.muted)
                                .fixedSize(horizontal: false, vertical: true)
                                .accessibilityIdentifier("home.daily.bonusPromise")
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    HangsPrimaryButton(
                        title: "Play daily",
                        isLoading: isStarting,
                        height: Metrics.pillHeight,
                        singleLineTitle: true,
                        fillsWidth: false,
                        action: play
                    )
                    .disabled(isStartDisabled)
                    .accessibilityIdentifier("home.daily.play")
                }
            }
        case let .played(summary):
            Button(action: play) {
                HangsCard(padding: Metrics.cardPadding) {
                    HStack(spacing: Theme.Hangs.Spacing.sm) {
                        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
                            // The days played share the overline's line, so the row stays low.
                            HStack(alignment: .firstTextBaseline, spacing: Theme.Hangs.Spacing.sm) {
                                title("Daily challenge · done")
                                if let days = shown.daysPlayed {
                                    Spacer(minLength: 0)
                                    Text("Days played: \(days)")
                                        .font(.hangsCaption)
                                        .foregroundStyle(Theme.Hangs.Colors.muted)
                                        .lineLimit(1)
                                        .accessibilityIdentifier("home.daily.daysPlayed")
                                }
                            }
                            HStack(spacing: Theme.Hangs.Spacing.sm) {
                                DailyMarkTiles(
                                    marks: DailyShareText.paddedMarks(summary.marks, total: summary.total),
                                    tileHeight: Metrics.tileHeight
                                )
                                .frame(maxWidth: Metrics.tilesWidth)
                                Text(verbatim: "\(summary.score)/\(summary.total)")
                                    .font(.hangsLabel)
                                    .monospacedDigit()
                                    .foregroundStyle(Theme.Hangs.Colors.ink)
                                    .fixedSize()
                                    .accessibilityIdentifier("home.daily.score")
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        if isStarting {
                            ProgressView().tint(Theme.Hangs.Colors.muted)
                        } else {
                            Image(systemName: "chevron.right")
                                .font(.hangsCaption.weight(.semibold))
                                .foregroundStyle(Theme.Hangs.Colors.mutedFaint)
                                .accessibilityHidden(true)
                        }
                    }
                }
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            .disabled(isStartDisabled)
            .accessibilityIdentifier("home.daily.open")
        }
    }

    /// The card title, as on the Home tiles: heavy label in ink over a regular
    /// muted caption. No date (founder 2026-12-01): the row is always today's.
    private func title(_ key: LocalizedStringKey) -> some View {
        Text(key)
            .font(.hangsLabel.weight(.heavy))
            .foregroundStyle(Theme.Hangs.Colors.ink)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func play() {
        onPlay(viewModel.day)
    }
}
