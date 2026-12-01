//
//  StartSetupOptionRow.swift
//  Hangs
//
//  #253: one answer of a start setup question, a title and the line under it
//  that says what it means, and on some questions small tags for when it
//  fits (founder 2026-12-01), and the option's illustration on the left
//  (two-colour print, docs/design/illustrations/start-setup/). Drawn like the rows of the age sheet
//  (`FamilyBandSheet`): a card with a check ring, the picked one outlined in
//  ink with the ring filled.
//

import SwiftUI

struct StartSetupOptionRow: View {
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    let title: Text
    let detail: Text
    var tags: [StartSetupTag] = []
    /// The illustration on the left; decorative.
    var image: Image?
    let isSelected: Bool
    let action: () -> Void

    init(
        title: Text,
        detail: Text,
        tags: [StartSetupTag] = [],
        image: Image? = nil,
        isSelected: Bool,
        action: @escaping () -> Void
    ) {
        self.title = title
        self.detail = detail
        self.tags = tags
        self.image = image
        self.isSelected = isSelected
        self.action = action
    }

    init(
        title: LocalizedStringKey,
        detail: LocalizedStringKey,
        tags: [StartSetupTag] = [],
        image: Image? = nil,
        isSelected: Bool,
        action: @escaping () -> Void
    ) {
        self.init(title: Text(title), detail: Text(detail), tags: tags, image: image, isSelected: isSelected, action: action)
    }

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            HStack(spacing: Theme.Hangs.Spacing.md) {
                // At accessibility text sizes the words need the width.
                if let image, !dynamicTypeSize.isAccessibilitySize {
                    illustration(image)
                }
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    title
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                    detail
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

    /// The artwork has its own dark-mode version in the asset catalog.
    private func illustration(_ image: Image) -> some View {
        image
            .resizable()
            .scaledToFit()
            .frame(width: Metrics.imageWidth, height: Metrics.imageHeight)
            .accessibilityHidden(true)
    }

    /// The tags flow in a row and wrap to the next line (founder 2026-12-01).
    private var tagRow: some View {
        FlowLayout(spacing: Theme.Hangs.Spacing.xs) { tagViews }
            .padding(.top, Theme.Hangs.Spacing.xxs)
    }

    private var tagViews: some View {
        ForEach(tags, id: \.self) { tag in
            Text(tag.title)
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
        /// The illustration slot: the artwork's 4:3 (96x72) at about 80 %.
        static let imageWidth: CGFloat = 78
        static let imageHeight: CGFloat = 58
        static let ringWidth: CGFloat = 2
        static let selectedBorder: CGFloat = 2
    }
}
