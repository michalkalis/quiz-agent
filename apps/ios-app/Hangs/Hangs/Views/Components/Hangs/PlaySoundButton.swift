//
//  PlaySoundButton.swift
//  Hangs
//
//  #267 — sound questions: plays the clip on its own. A white pill on the
//  question card, plain text on the result (founder 2026-12-26: "decentnejšie").
//

import SwiftUI

struct PlaySoundButton: View {
    enum Look {
        /// On a category card, in the look of the Repeat button beside it.
        case card
        /// On the result: no plate, as quiet as the source link.
        case quiet
    }

    let look: Look
    let phase: SoundClipPhase
    var isEnabled = true
    let action: () -> Void

    @ScaledMetric(relativeTo: .caption) private var glyphWidth: CGFloat = 16

    private enum Metrics {
        static let pillHeight: CGFloat = 32
        static let tapHeight: CGFloat = 44
    }

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            label
                .frame(minHeight: Metrics.tapHeight)
                .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .disabled(!isEnabled)
        .opacity(isEnabled ? 1 : 0.55)
    }

    @ViewBuilder private var label: some View {
        switch look {
        case .card:
            content
                .foregroundStyle(Theme.Hangs.Category.chipText)
                .padding(.horizontal, Theme.Hangs.Spacing.sm)
                .frame(minHeight: Metrics.pillHeight)
                .background(Capsule().fill(Theme.Hangs.Category.chipFill))
        case .quiet:
            content
                .foregroundStyle(Theme.Hangs.Colors.muted)
        }
    }

    private var content: some View {
        HStack(spacing: Theme.Hangs.Spacing.xxs) {
            glyph
                .frame(width: glyphWidth)
                .accessibilityHidden(true)
            Text("Play sound", comment: "#267: button that plays only the sound a question is about, on the question and on its result")
        }
        .font(.hangsCaption.weight(.semibold))
        .lineLimit(1)
    }

    @ViewBuilder private var glyph: some View {
        switch phase {
        case .idle: Image(systemName: "play.fill")
        case .loading: ProgressView().controlSize(.mini).tint(look == .card ? Theme.Hangs.Category.chipText : Theme.Hangs.Colors.muted)
        case .playing: Image(systemName: "speaker.wave.2.fill")
        }
    }
}
