//
//  HomePlayStyleCard.swift
//  Hangs
//
//  #253 (founder 2026-11-29/30, 2026-12-01): the Home card "How you play",
//  built like the lobby's "Game rules" row: its title, what is set in up to
//  two lines ("Slovenčina · Random difficulty" / "Relaxed · By voice ·
//  8 questions") and a chevron; a tap opens the sheet with the settings.
//

import SwiftUI

struct HomePlayStyleCard: View {
    /// The first line: language and difficulty; empty hides it.
    var quizLine: [QuizViewModel.PlayStylePart] = []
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
                        if !quizLine.isEmpty {
                            Self.summaryText(quizLine)
                                .font(.hangsCaption)
                                .foregroundStyle(Theme.Hangs.Colors.muted)
                                .accessibilityIdentifier("home.playStyle.quiz")
                        }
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
        case .pace(.fast): Text("Timed")
        case .pace(.explained): Text("Relaxed")
        case .sound(.voice): Text("Audio on")
        case .sound(.quiet): Text("Audio off")
        case let .questions(count): Text("\(count) questions")
        case let .language(name): Text(verbatim: name)
        case .difficulty("easy"): Text("Easy difficulty")
        case .difficulty("medium"): Text("Medium difficulty")
        case .difficulty("hard"): Text("Hard difficulty")
        case .difficulty: Text("Random difficulty")
        }
    }
}
