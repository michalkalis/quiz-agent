//
//  RoomAwaitingQuestionView.swift
//  Hangs
//
//  #256.6b: the game together caught up with a custom pack still being made.
//  Solo's waiting slot (`QuestionView.awaitingQuestionBody`, #182) for every
//  phone in the room: calm, obviously not the end, nothing to tap. ✕ in the
//  top bar still leaves.
//

import SwiftUI

struct RoomAwaitingQuestionView: View {
    @ObservedObject var viewModel: RoomViewModel

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            RoomPlayersStrip(players: viewModel.players, answered: [])
            VStack(spacing: Theme.Hangs.Spacing.md) {
                ProgressView()
                    .controlSize(.large)
                    .tint(Theme.Hangs.Colors.ink)
                Text("Preparing the next question…")
                    .font(.hangsTitle)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                Text("Questions are added as you play. The quiz goes on by itself for everyone once the next one is ready.")
                    .font(.hangsBody(Metrics.bodySize))
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(Theme.Hangs.Spacing.xl)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            // Solo's dashed slot where the next card will land: the game goes on.
            .background(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.deck, style: .continuous)
                    .strokeBorder(Theme.Hangs.Colors.track, style: Metrics.ghostDash)
            )
            .padding(.vertical, Theme.Hangs.Spacing.sm)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("room.awaitingQuestion")
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.bottom, Theme.Hangs.Spacing.md)
    }

    private enum Metrics {
        static let bodySize: CGFloat = 17
        static let ghostDash = StrokeStyle(lineWidth: 1.5, dash: [6, 6])
    }
}
