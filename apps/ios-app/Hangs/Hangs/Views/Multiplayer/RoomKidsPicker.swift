//
//  RoomKidsPicker.swift
//  Hangs
//
//  #257.9 (founder 2026-12-09): "Topics for kids" inside "What we play": the
//  age first (the same bands as Home's "With kids"), then one topic of that
//  age. A kids topic is played on its own, so choosing one replaces the
//  categories or pack picked on the sheet before it.
//

import SwiftUI

struct RoomKidsPicker: View {
    @ObservedObject var viewModel: RoomViewModel
    @Binding var picked: RoomContent
    @State private var band: FamilyBand
    let onBack: () -> Void

    init(viewModel: RoomViewModel, picked: Binding<RoomContent>, onBack: @escaping () -> Void = {}) {
        self.viewModel = viewModel
        self.onBack = onBack
        _picked = picked
        _band = State(initialValue: picked.wrappedValue.kids?.band ?? viewModel.kidsBands.first ?? .kids4to6)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            header
            list
        }
        .padding(Theme.Hangs.Spacing.md)
    }

    private var header: some View {
        HStack {
            Button("Back", action: onBack)
                .font(.hangsButton)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .accessibilityIdentifier("room.kids.back")
            Text("Topics for kids")
                .font(.hangsHeading)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .frame(maxWidth: .infinity)
                .accessibilityAddTraits(.isHeader)
            // Balances Back so the title stays centred, like the sheet's own header.
            // a11y-id: hidden spacer, not a control
            Button("Back") {}
                .font(.hangsButton)
                .hidden()
                .accessibilityHidden(true)
        }
    }

    private var list: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                HStack(spacing: Theme.Hangs.Spacing.xs) {
                    ForEach(viewModel.kidsBands, id: \.self) { chip($0) }
                }
                HangsCard {
                    VStack(spacing: 0) {
                        let topics = viewModel.kidsTopics(for: band)
                        ForEach(topics) { topic in
                            row(topic)
                            if topic.id != topics.last?.id { HangsDivider() }
                        }
                    }
                }
                Text("A kids topic is played on its own, with more time to answer and no ranking at the end.")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityIdentifier("room.kids.note")
            }
        }
        .scrollBounceBehavior(.basedOnSize)
    }

    private func chip(_ option: FamilyBand) -> some View {
        let isOn = option == band
        return Button {
            band = option
        } label: {
            Text(verbatim: option.label)
                .font(.hangsLabel)
                .foregroundStyle(isOn ? Theme.Hangs.Colors.textOnAction : Theme.Hangs.Colors.ink)
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .frame(minWidth: Metrics.chipHeight, minHeight: Metrics.chipHeight)
                .background(Capsule().fill(isOn ? Theme.Hangs.Colors.action : Theme.Hangs.Colors.bgCard))
                .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.hairline))
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(Text(option.spokenLabel))
        .accessibilityAddTraits(isOn ? .isSelected : [])
        .accessibilityIdentifier("room.kids.band.\(option.rawValue)")
    }

    private func row(_ topic: FamilyTopic) -> some View {
        let isOn = picked.kids?.band == band && picked.kids?.topic == topic
        return Button {
            picked = .kids(band: band, topic: topic)
        } label: {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                Text(verbatim: topic.name)
                    .font(.hangsLabel)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .lineLimit(2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if isOn {
                    Image(systemName: "checkmark")
                        .font(.hangsBody(Metrics.checkSize, weight: .semibold))
                        .foregroundStyle(Theme.Hangs.Colors.accentPrimary)
                        .accessibilityHidden(true)
                }
            }
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.xs)
            .frame(minHeight: Metrics.rowHeight)
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isOn ? .isSelected : [])
        .accessibilityIdentifier("room.kids.topic.\(topic.key)")
    }

    private enum Metrics {
        static let rowHeight: CGFloat = 56
        static let chipHeight: CGFloat = 44
        static let checkSize: CGFloat = 15
    }
}
