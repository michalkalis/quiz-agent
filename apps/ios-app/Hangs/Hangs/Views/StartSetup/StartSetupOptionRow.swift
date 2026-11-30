//
//  StartSetupOptionRow.swift
//  Hangs
//
//  #253: one answer of a start setup question, a title and the line under it
//  that says what it means. Drawn like the rows of the age sheet
//  (`FamilyBandSheet`): a card with a check ring, the picked one outlined in
//  ink with the ring filled.
//

import SwiftUI

struct StartSetupOptionRow: View {
    let title: LocalizedStringKey
    let detail: LocalizedStringKey
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            HStack(spacing: Theme.Hangs.Spacing.md) {
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    Text(title)
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                    Text(detail)
                        .font(.hangsBody)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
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
        static let ringWidth: CGFloat = 2
        static let selectedBorder: CGFloat = 2
    }
}
