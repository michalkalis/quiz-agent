//
//  HomeTogether.swift
//  Hangs
//
//  #257.8 (founder 2026-12-08, live design variant A): the game together opens
//  from Home. "Multiplayer" sits beside Start, and a calm one-line notice above
//  the buttons says a game is nearby (never the host's name). Both leave with
//  "With kids" (#257.9) and with the server switch.
//

import SwiftUI

/// The bottom row of Home: Start (the main one, wider) and Multiplayer.
struct HomeStartRow<Start: View>: View {
    /// Nil leaves Multiplayer out (switch off, kids on, inspector tests).
    let together: TogetherEntry?
    @ViewBuilder let start: Start
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.xs) {
            if let together {
                HomeNearbyNotice(entry: together)
            }
            layout {
                start
                if let together {
                    HomeMultiplayerButton(fillsWidth: dynamicTypeSize.isAccessibilitySize) {
                        together.openSheet(source: .button)
                    }
                }
            }
        }
    }

    /// Side by side; stacked when the text size leaves no room for both.
    private var layout: AnyLayout {
        dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(spacing: Theme.Hangs.Spacing.xs))
            : AnyLayout(HStackLayout(spacing: Theme.Hangs.Spacing.xs))
    }
}

/// The second, quieter button: a white pill with the picture and the word.
struct HomeMultiplayerButton: View {
    /// Stacked under Start: as wide as Start. Beside it, only as wide as its words.
    var fillsWidth = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: Theme.Hangs.Spacing.xxs) {
                Image(.setupMultiplayer)
                    .resizable()
                    .scaledToFit()
                    .frame(height: 38)
                    .accessibilityHidden(true)
                Text("Together")
                    .font(.hangsLabel.weight(.heavy))
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .padding(.leading, Theme.Hangs.Spacing.xs)
            .padding(.trailing, Theme.Hangs.Spacing.md)
            .frame(minHeight: 56)
            .frame(maxWidth: fillsWidth ? .infinity : nil)
            .background(Capsule().fill(Theme.Hangs.Colors.bgCard))
            .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.hairline, lineWidth: 1))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("home.multiplayer")
    }
}

/// "A game is nearby": shown only while the room Home keeps has found one.
struct HomeNearbyNotice: View {
    @ObservedObject var entry: TogetherEntry

    var body: some View {
        if let room = entry.room {
            Notice(room: room) { entry.openSheet(source: .nearbyNotice) }
        }
    }

    private struct Notice: View {
        @ObservedObject var room: RoomViewModel
        let open: () -> Void
        @Environment(\.accessibilityReduceMotion) private var reduceMotion
        /// What is drawn. It follows the search through `withAnimation`: the
        /// notice comes and goes in the bar under the buttons, so only a change
        /// made inside an animation moves Start and the scroll inset with it.
        @State private var shownCount: Int?

        var body: some View {
            Group { noticeBody }
                .onChange(of: room.nearby.count, initial: true) { _, count in
                    withAnimation(reduceMotion || shownCount == nil ? nil : .snappy(duration: 0.4)) { shownCount = HomeNearbyNotice.retainedCount(count) }
                }
        }

        @ViewBuilder private var noticeBody: some View {
            if let line = HomeNearbyNotice.line(nearbyCount: shownCount ?? room.nearby.count) {
                Button(action: open) {
                    HStack(spacing: Theme.Hangs.Spacing.sm) {
                        Text(line)
                            .font(.hangsCaption.weight(.semibold))
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .fixedSize(horizontal: false, vertical: true)
                        Text("Join")
                            .font(.hangsCaption.weight(.heavy))
                            .padding(.horizontal, Theme.Hangs.Spacing.sm)
                            .padding(.vertical, Theme.Hangs.Spacing.xxs + 1)
                            .background(Capsule().fill(Theme.Hangs.Category.errorOffline.text))
                            .foregroundStyle(Theme.Hangs.Category.errorOffline.fill)
                    }
                    .foregroundStyle(Theme.Hangs.Category.errorOffline.text)
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
                    .padding(.vertical, Theme.Hangs.Spacing.xs + 3)
                    .background(
                        RoundedRectangle(cornerRadius: Theme.Hangs.Radius.cardInner, style: .continuous)
                            .fill(Theme.Hangs.Category.errorOffline.fill)
                    )
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("home.nearbyNotice")
                .transition(reduceMotion ? .identity : .opacity)
            }
        }
    }

    /// What the notice keeps drawn: nothing once no game is nearby, so the
    /// live count is read again when one turns up (the observer is gone while
    /// the notice is hidden and could not refill it).
    static func retainedCount(_ count: Int) -> Int? {
        count == 0 ? nil : count
    }

    /// One game or several; no host names on Home. Nil when none is nearby.
    static func line(nearbyCount: Int) -> LocalizedStringKey? {
        switch nearbyCount {
        case 0: nil
        case 1: "A game is nearby"
        default: "More games are nearby"
        }
    }
}
