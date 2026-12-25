//
//  HomeSetupTile.swift
//  Hangs
//
//  #257.3 (founder 2026-12-08, live design variant A): a Home tile is a
//  switch with a picture, a title and one status line ("Voice: Listens for
//  commands"). On = ink ring, the picture in colour and a check; off = the
//  picture greyed out. Until the player touches a tile once, the pictures
//  breathe to say "these are yours to switch" (never with Reduce Motion).
//

import SwiftUI

struct HomeSetupTile: View {
    let imageName: String
    let title: LocalizedStringKey
    let status: LocalizedStringKey
    let isOn: Bool
    /// The picture breathes (the player has not touched a tile yet).
    var attention = false
    /// Offsets the second tile's breath so the two do not pulse in step.
    var attentionDelay: Double = 0
    let action: () -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
                picture
                Spacer(minLength: 0)
                Text(title)
                    .font(.hangsLabel.weight(.heavy))
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .lineLimit(dynamicTypeSize.isAccessibilitySize ? 2 : 1)
                    .minimumScaleFactor(0.8)
                Text(status)
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, Theme.Hangs.Spacing.sm)
            .padding(.vertical, Theme.Hangs.Spacing.sm)
            .frame(maxWidth: .infinity, minHeight: Metrics.minHeight, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.card, style: .continuous)
                    .fill(Theme.Hangs.Colors.bgCard)
            )
            .overlay(
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.card, style: .continuous)
                    .strokeBorder(isOn ? Theme.Hangs.Colors.ink : Theme.Hangs.Colors.hairline, lineWidth: isOn ? 2.5 : 1)
            )
            .overlay(alignment: .topTrailing) { check }
            .contentShape(.rect(cornerRadius: Theme.Hangs.Radius.card))
        }
        .buttonStyle(.plain)
        .animation(reduceMotion ? nil : .snappy(duration: 0.3), value: isOn)
        .sensoryFeedback(.selection, trigger: isOn)
        .accessibilityLabel(Text(title))
        .accessibilityValue(isOn ? Text("On") : Text("Off"))
        .accessibilityHint(Text(status))
        .accessibilityAddTraits(.isToggle)
    }

    private var picture: some View {
        Image(imageName)
            .resizable()
            .scaledToFit()
            .frame(height: Metrics.pictureHeight)
            .frame(maxWidth: .infinity, alignment: .leading)
            .grayscale(isOn ? 0 : 1)
            .opacity(isOn ? 1 : 0.45)
            .modifier(AttentionBreath(active: attention && !reduceMotion, delay: attentionDelay))
            .accessibilityHidden(true)
    }

    private var check: some View {
        ZStack {
            Circle().fill(isOn ? Theme.Hangs.Colors.ink : Color.clear)
            Circle().strokeBorder(Theme.Hangs.Colors.hairline, lineWidth: isOn ? 0 : 1.5)
            Image(systemName: "checkmark")
                .font(.hangsCaption.weight(.heavy))
                .foregroundStyle(Theme.Hangs.Colors.bgCard)
                .scaleEffect(isOn ? 1 : 0.01)
        }
        .frame(width: 22, height: 22)
        .padding(Theme.Hangs.Spacing.sm)
        .accessibilityHidden(true)
    }

    private enum Metrics {
        static let minHeight: CGFloat = 128
        static let pictureHeight: CGFloat = 56
    }
}

/// A slow breath on the picture: it grows a little and settles, forever, until
/// the player touches a tile. A plain view when inactive, so it costs nothing.
private struct AttentionBreath: ViewModifier {
    let active: Bool
    let delay: Double

    func body(content: Content) -> some View {
        if active {
            content.phaseAnimator([1.0, 1.1]) { view, scale in
                view.scaleEffect(scale, anchor: .leading)
            } animation: { _ in
                .easeInOut(duration: 1.1).delay(delay)
            }
        } else {
            content
        }
    }
}
