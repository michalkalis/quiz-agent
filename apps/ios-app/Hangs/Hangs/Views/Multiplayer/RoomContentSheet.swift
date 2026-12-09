//
//  RoomContentSheet.swift
//  Hangs
//
//  #232 (founder 2026-11-14, variant 5A): "What we play" — categories, or one
//  of the host's custom packs. #249.1: the categories are chosen right here as
//  the same vertical list as solo (the room's own choice, never solo's). A pack still being made
//  shows how far it is; #256.6b: it can be picked once its first questions are
//  ready (the server may still refuse, and says why).
//

import SwiftUI

struct RoomContentSheet: View {
    private enum Metrics {
        static let rowHeight: CGFloat = 56
        static let checkSize: CGFloat = 15
    }

    @Environment(\.dismiss) private var dismiss
    @ObservedObject var viewModel: RoomViewModel
    @ObservedObject var packs: MyPacksViewModel
    @State private var picked: RoomContent
    @State private var pickedCategories: [String]
    @State private var showingOrderFlow = false
    @State private var showingKids: Bool
    /// #256.6a: what the "Custom topic for this group" row needs; nil (previews,
    /// tests of the list alone) leaves the picker as it was.
    private let createPack: MyPacksCreatePack?

    /// `orderFlowOpen` starts the sheet with the order flow already up: tests
    /// cannot read a tap's @State change out of a hosted view.
    init(viewModel: RoomViewModel, packs: MyPacksViewModel, createPack: MyPacksCreatePack? = nil, orderFlowOpen: Bool = false, kidsOpen: Bool = false) {
        _showingOrderFlow = State(initialValue: orderFlowOpen)
        _showingKids = State(initialValue: kidsOpen)
        self.viewModel = viewModel
        self.packs = packs
        self.createPack = createPack
        _picked = State(initialValue: viewModel.content)
        _pickedCategories = State(initialValue: viewModel.offeredCategories)
    }

    var body: some View {
        // #257.9: the kids topics take the sheet's place, with their own Back.
        Group {
            if showingKids {
                RoomKidsPicker(viewModel: viewModel, picked: $picked) { showingKids = false }
            } else {
                sheetContent
            }
        }
        .presentationDetents([.large])
    }

    private var sheetContent: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            HStack {
                Button("Cancel") { dismiss() }
                    .font(.hangsButton)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .accessibilityIdentifier("room.content.cancel")
                Text("What we play")
                    .font(.hangsHeading)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .frame(maxWidth: .infinity)
                Button("Done", action: done)
                    .font(.hangsButton)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .accessibilityIdentifier("room.content.done")
            }
            ScrollView {
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                    HangsSectionLabel(text: "Categories")
                    CategoryListView(categories: categoriesBinding, extras: viewModel.extraCategories(), showsSelection: picked == .categories)
                    if !viewModel.kidsBands.isEmpty { kidsRow }
                    if canOrderPack || !packRows.isEmpty {
                        HangsSectionLabel(text: "My packs")
                        HangsCard {
                            VStack(spacing: 0) {
                                if canOrderPack { createPackRow }
                                ForEach(packRows) { order in
                                    if canOrderPack || order.id != packRows.first?.id { HangsDivider() }
                                    packOption(order)
                                }
                            }
                        }
                    }
                    Text("Everyone plays the same questions. Only you need the pack.")
                        .font(.hangsCaption)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .padding(Theme.Hangs.Spacing.md)
        .task { if viewModel.packsEnabled() { await packs.refresh() } }
        // The order keeps running behind the sheet; closing it shows the new
        // order in the list ("N of M ready", selectable from its first questions).
        .sheet(isPresented: $showingOrderFlow, onDismiss: orderFlowDismissed) {
            if let createPack {
                OrderPackFlowView(
                    viewModel: createPack.orderViewModel,
                    // Playing a pack solo from inside a game together makes no
                    // sense: "Start quiz" just returns to the picker.
                    onPlayPack: { _ in showingOrderFlow = false },
                    onClose: { showingOrderFlow = false }
                )
            }
        }
    }

    /// #257.9: one row, for the rare kids game; it opens the kids topics.
    private var kidsRow: some View {
        HangsCard {
            Button {
                showingKids = true
            } label: {
                HStack(spacing: Theme.Hangs.Spacing.sm) {
                    VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                        Text("Topics for kids")
                            .font(.hangsLabel)
                            .foregroundStyle(Theme.Hangs.Colors.ink)
                        if let kids = picked.kids {
                            Text(verbatim: RoomViewModel.kidsLine(topic: kids.topic.name, band: kids.band))
                                .font(.hangsCaption)
                                .foregroundStyle(Theme.Hangs.Colors.muted)
                                .lineLimit(1)
                                .accessibilityIdentifier("room.content.kids.summary")
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    Image(systemName: "chevron.right")
                        .font(.hangsCaption.weight(.semibold))
                        .foregroundStyle(Theme.Hangs.Colors.mutedFaint)
                        .accessibilityHidden(true)
                }
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .padding(.vertical, Theme.Hangs.Spacing.xs)
                .frame(minHeight: Metrics.rowHeight)
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(picked.kids != nil ? .isSelected : [])
            .accessibilityIdentifier("room.content.kids")
        }
    }

    /// Ordering is on for this player (the Home create-pack row's condition)
    /// and packs are on for rooms.
    private var canOrderPack: Bool {
        guard let createPack else { return false }
        return viewModel.packsEnabled() && createPack.appConfig.ordersEnabled
    }

    /// An action, not a choice: no radio or checkmark, a plus and a chevron.
    private var createPackRow: some View {
        Button {
            viewModel.analytics.track(.packOrderOpened(source: .roomContent))
            createPack?.orderViewModel.prepareForPresentation(defaultLanguage: createPack?.defaultLanguage ?? "")
            showingOrderFlow = true
        } label: {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                Image(systemName: "plus")
                    .font(.hangsLabel)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    Text("Custom topic for this group")
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.blue)
                        .lineLimit(2)
                    Text("A quiz made to order, every question checked")
                        .font(.hangsCaption)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                Image(systemName: "chevron.right")
                    .font(.hangsCaption.weight(.semibold))
                    .foregroundStyle(Theme.Hangs.Colors.mutedFaint)
                    .accessibilityHidden(true)
            }
            .foregroundStyle(Theme.Hangs.Colors.blue)
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.xs)
            .frame(minHeight: Metrics.rowHeight)
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("room.content.createPack")
    }

    private func orderFlowDismissed() {
        Task { await packs.refresh() }
    }

    /// A tap on a category picks the categories over a pack (mutually exclusive).
    private var categoriesBinding: Binding<[String]> {
        Binding(
            get: { pickedCategories },
            set: {
                pickedCategories = $0
                picked = .categories
            }
        )
    }

    /// Delivered packs and packs still being made; failed orders stay out.
    private var packRows: [OrderSnapshot] {
        guard viewModel.packsEnabled() else { return [] }
        return packs.orders.filter { $0.isPlayable || !$0.isTerminal }
    }

    @ViewBuilder private func packOption(_ order: OrderSnapshot) -> some View {
        if order.isFinishedPack, let packId = order.packId {
            option(.pack(id: packId, title: order.displayTitle), title: Text(verbatim: order.displayTitle), detail: nil)
                .accessibilityIdentifier("room.content.pack.\(order.id)")
        } else if order.isPlayable, order.readyCount >= 1, let packId = order.packId {
            option(.pack(id: packId, title: order.displayTitle), title: Text(verbatim: order.displayTitle), detail: Text("\(order.readyCount) of \(order.targetCount) ready"))
                .accessibilityIdentifier("room.content.pack.\(order.id)")
        } else {
            option(nil, title: Text(verbatim: order.displayTitle), detail: Text("\(order.readyCount) of \(order.targetCount) ready"))
                .accessibilityIdentifier("room.content.pack.\(order.id)")
        }
    }

    /// One choice; `content` nil = not selectable yet.
    private func option(_ content: RoomContent?, title: Text, detail: Text?) -> some View {
        // a11y-id: call-site
        Button {
            if let content { picked = content }
        } label: {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    title
                        .font(.hangsLabel)
                        .foregroundStyle(content == nil ? Theme.Hangs.Colors.muted : Theme.Hangs.Colors.ink)
                        .lineLimit(2)
                    if let detail {
                        detail
                            .font(.hangsCaption)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                if content != nil, content == picked {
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
        .disabled(content == nil)
        .accessibilityAddTraits(content != nil && content == picked ? .isSelected : [])
    }

    private func done() {
        let choice = picked
        dismiss()
        let categories = pickedCategories
        Task { await viewModel.play(choice, categories: categories) }
    }
}
