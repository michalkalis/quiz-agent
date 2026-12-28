//
//  RoomOptionsScroll.swift
//  Hangs
//
//  #240.3: the A–D options of a game together, in solo's scroll region
//  (`QuestionView.mcqOptions`). On a small phone four long options are taller
//  than the screen has room for; unscrolled they pushed ✕ off the top and
//  squeezed each other.
//

import SwiftUI

/// As tall as the options when they fit (no scrolling, no bounce); otherwise
/// it takes what the question card's minimum leaves and scrolls, with the
/// indicator and a bottom fade saying that more follows.
struct RoomOptionsScroll<Options: View>: View {
    @ViewBuilder let options: Options
    @State private var contentHeight: CGFloat = 0
    @State private var hasMore = false

    var body: some View {
        ScrollView(.vertical) { options }
            .scrollBounceBehavior(.basedOnSize)
            .scrollIndicators(.visible)
            .scrollIndicatorsFlash(onAppear: true)
            // Depends on the width only, never on this frame, so it cannot loop.
            .onScrollGeometryChange(for: CGFloat.self) { $0.contentSize.height } action: { _, height in
                contentHeight = height
            }
            .onScrollGeometryChange(for: Bool.self) { geometry in
                geometry.contentOffset.y + geometry.containerSize.height < geometry.contentSize.height - 1
            } action: { _, more in
                hasMore = more
            }
            .overlay(alignment: .bottom) {
                if hasMore { fade }
            }
            .frame(maxHeight: contentHeight > 0 ? contentHeight : nil)
            .layoutPriority(1)
            .accessibilityIdentifier("room.question.options")
    }

    private var fade: some View {
        LinearGradient(
            colors: [Theme.Hangs.Colors.bg.opacity(0), Theme.Hangs.Colors.bg],
            startPoint: .top,
            endPoint: .bottom
        )
        .frame(height: 56)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}
