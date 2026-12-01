//
//  StartSetupOptionRow.swift
//  Hangs
//
//  #253: one answer of a start setup question, a title and the line under it
//  that says what it means, and on some questions small tags for when it
//  fits (founder 2026-12-01). Room for a picture on the left (style still
//  open), none shipped yet. Drawn like the rows of the age sheet
//  (`FamilyBandSheet`): a card with a check ring, the picked one outlined in
//  ink with the ring filled.
//

import SwiftUI

struct StartSetupOptionRow: View {
    let title: LocalizedStringKey
    let detail: LocalizedStringKey
    var tags: [LocalizedStringKey] = []
    /// The illustration on the left; nil until the founder picks a style.
    var image: Image?
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            HStack(spacing: Theme.Hangs.Spacing.md) {
                if let image {
                    image
                        .resizable()
                        .scaledToFit()
                        .frame(width: Metrics.image, height: Metrics.image)
                        .accessibilityHidden(true)
                }
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    Text(title)
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                    Text(detail)
                        .font(.hangsBody)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
                    if !tags.isEmpty { tagRow }
                }
                .multilineTextAlignment(.leading)
                .frame(maxWidth: .infinity, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
                checkMark
            }
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.sm)
            .frame(maxWidth: .infinity, minHeight: Metrics.rowHeight)
            .background(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.card, style: .continuous)
                    .fill(Theme.Hangs.Colors.bgCard)
                    .strokeBorder(
                        isSelected ? Theme.Hangs.Colors.ink : Theme.Hangs.Colors.hairline,
                        lineWidth: isSelected ? Metrics.selectedBorder : 1
                    )
            )
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(isSelected ? [.isButton, .isSelected] : .isButton)
    }

    /// The tags in one row, stacked when a larger text size leaves no room.
    private var tagRow: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: Theme.Hangs.Spacing.xs) { tagViews }
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) { tagViews }
        }
        .padding(.top, Theme.Hangs.Spacing.xxs)
    }

    private var tagViews: some View {
        ForEach(tags.indices, id: \.self) { index in
            Text(tags[index])
                .font(.hangsCaption)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .lineLimit(1)
                .padding(.horizontal, Theme.Hangs.Spacing.xs)
                .padding(.vertical, Theme.Hangs.Spacing.xxs)
                .background(Capsule().strokeBorder(Theme.Hangs.Colors.hairline, lineWidth: 1))
        }
    }

    private var checkMark: some View {
        ZStack {
            if isSelected {
                Circle().fill(Theme.Hangs.Colors.ink)
                Image(systemName: "checkmark")
                    .font(.hangsCaption.weight(.bold))
                    .foregroundStyle(Theme.Hangs.Colors.bgCard)
            } else {
                Circle().strokeBorder(Theme.Hangs.Colors.track, lineWidth: Metrics.ringWidth)
            }
        }
        .frame(width: Metrics.check, height: Metrics.check)
        .accessibilityHidden(true)
    }

    private enum Metrics {
        /// The age sheet's row height, check ring and outline.
        static let rowHeight: CGFloat = 80
        static let check: CGFloat = 24
        /// The illustration slot, about the row's text height.
        static let image: CGFloat = 48
        static let ringWidth: CGFloat = 2
        static let selectedBorder: CGFloat = 2
    }
}
