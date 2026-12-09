//
//  AcceptAnswerPill.swift
//  Hangs
//
//  #255 step 255.5 (founder 2026-12-09): after a report that said "My answer
//  should have counted", the thank-you on the result screen carries one
//  button to take the point. Unlike the plain thank-you it does not fade: it
//  stays until the player taps the button or leaves the result. It sits in the
//  screen's column between the card and Next, so it never covers Next.
//

import SwiftUI

struct AcceptAnswerPill: View {
    let state: AcceptAnswerOfferState
    let onAccept: () -> Void

    private var isTaking: Bool {
        if case .taking = state { return true }
        return false
    }

    private var failed: Bool {
        if case .failed = state { return true }
        return false
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                Text("Thanks, we'll take a look.")
                    .font(.hangsBody.weight(.semibold))
                    .accessibilityIdentifier("result.acceptOffer.thanks")
                if failed {
                    Text("Couldn't add the point. Try again.")
                        .font(.hangsCaption)
                        .accessibilityIdentifier("result.acceptOffer.failure")
                } else {
                    Text("Think your answer was right?")
                        .font(.hangsCaption)
                        .opacity(0.8)
                }
            }
            .foregroundStyle(Theme.Hangs.Colors.bgCard)
            .fixedSize(horizontal: false, vertical: true)

            Button(action: onAccept) {
                ZStack {
                    Text("Give me the point").opacity(isTaking ? 0 : 1)
                    if isTaking { ProgressView() }
                }
                .font(.hangsBody.weight(.semibold))
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .frame(maxWidth: .infinity, minHeight: 44)
                .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
                .contentShape(Capsule())
            }
            .buttonStyle(.plain)
            .disabled(isTaking)
            .accessibilityLabel(Text("Give me the point"))
            .accessibilityIdentifier("result.acceptOffer.button")
        }
        .padding(Theme.Hangs.Spacing.sm)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.Hangs.Colors.ink, in: RoundedRectangle(cornerRadius: Theme.Hangs.Radius.cardInner))
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.bottom, Theme.Hangs.Spacing.sm)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("result.acceptOffer")
    }
}

/// The small mark under the answer once the player took the point.
struct AcceptedByYouChip: View {
    var body: some View {
        Label("Accepted by you", systemImage: "checkmark")
            .font(.hangsCaption.weight(.semibold))
            .foregroundStyle(Theme.Hangs.Colors.muted)
            .lineLimit(1)
            .padding(.horizontal, Theme.Hangs.Spacing.sm)
            .frame(minHeight: 28)
            .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.hairline, lineWidth: 1))
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("result.acceptedChip")
    }
}
