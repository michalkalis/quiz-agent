//
//  HomePlayStyleCard.swift
//  Hangs
//
//  #253 (founder 2026-11-29/30): the Home card "How you play" under the
//  settings card, built like the lobby's "Game rules" row: its title, what
//  is set ("Fast · By voice · 8 questions") and a chevron; a tap opens the
//  sheet with the rest of the settings.
//

import SwiftUI

struct HomePlayStyleCard: View {
    let summary: [QuizViewModel.PlayStylePart]
    let action: () -> Void

    var body: some View {
        HangsCard {
            Button(action: action) {
                HStack(spacing: Theme.Hangs.Spacing.sm) {
                    VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                        Text("How you play")
                            .font(.hangsLabel)
                            .foregroundStyle(Theme.Hangs.Colors.ink)
                        Self.summaryText(summary)
                            .font(.hangsCaption)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .accessibilityIdentifier("home.playStyle.summary")
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    Image(systemName: "chevron.right")
                        .font(.hangsCaption.weight(.semibold))
                        .foregroundStyle(Theme.Hangs.Colors.mutedFaint)
                }
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .padding(.vertical, Theme.Hangs.Spacing.sm)
                .frame(minHeight: Metrics.rowHeight)
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("home.playStyle")
        }
    }

    /// The parts joined with " · ", each in the screen's language.
    static func summaryText(_ parts: [QuizViewModel.PlayStylePart]) -> Text {
        parts.enumerated().reduce(Text(verbatim: "")) { text, item in
            let part = item.element.text
            return item.offset == 0 ? part : text + Text(verbatim: " · ") + part
        }
    }

    private enum Metrics {
        /// The lobby's "Game rules" row height.
        static let rowHeight: CGFloat = 56
    }
}

extension QuizViewModel.PlayStylePart {
    var text: Text {
        switch self {
        case .kids: Text("With kids")
        case .pace(.fast): Text("Fast")
        case .pace(.explained): Text("With explanations")
        case .sound(.voice): Text("By voice")
        case .sound(.quiet): Text("Quietly")
        case let .questions(count): Text("\(count) questions")
        }
    }
}
