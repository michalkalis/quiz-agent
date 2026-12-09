//
//  RoomFinalView+Kids.swift
//  Hangs
//
//  #257.9: the end of a kids game together: no winner, no ranks, no awards and
//  no share picture (it is a ranking). A hero card names the topic and age,
//  then everyone with how many they knew, in join order.
//

import SwiftUI

extension RoomFinalView {
    var kidsHero: some View {
        let topic = viewModel.state?.topic?.name ?? ""
        let style = Theme.Hangs.Category.style(forPack: viewModel.state?.topic?.key)
        return VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
            Text("Finished")
                .font(.hangsMonoLabel)
                .textCase(.uppercase)
            Text(verbatim: topic)
                .font(.hangsDisplaySM)
                .hangsHeadlineFit()
                .accessibilityIdentifier("room.final.kids.topic")
            if let band = viewModel.state?.ageBand.flatMap(FamilyBand.init(rawValue:)) {
                Text(verbatim: band.label)
                    .font(.hangsLabel)
                    .accessibilityLabel(Text(band.spokenLabel))
            }
        }
        .foregroundStyle(style.text)
        .padding(Theme.Hangs.Spacing.xl)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: Theme.Hangs.Radius.deck, style: .continuous)
                .fill(style.fill)
        )
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("room.final.kids")
    }

    var kidsPlayers: some View {
        HangsCard {
            VStack(spacing: 0) {
                let rows = viewModel.rankRows
                ForEach(rows) { row in
                    HStack(spacing: Theme.Hangs.Spacing.sm) {
                        RoomPlayerAvatar(name: row.name, color: row.color, size: 28)
                        Group {
                            if row.isYou {
                                Text("\(row.name) (you)")
                            } else {
                                Text(verbatim: row.name)
                            }
                        }
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        Text("\(row.correctCount) of \(viewModel.state?.maxQuestions ?? 0) correct")
                            .font(.hangsCaption)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                    }
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
                    .frame(minHeight: 52)
                    .accessibilityElement(children: .combine)
                    .accessibilityIdentifier("room.final.kids.player.\(row.id)")
                    if row.id != rows.last?.id { HangsDivider() }
                }
            }
        }
    }
}

extension RoomViewModel {
    /// #257.9: false for a kids game; absent (an older server) is ranked.
    var isRanked: Bool { state?.isRanked ?? true }
}
