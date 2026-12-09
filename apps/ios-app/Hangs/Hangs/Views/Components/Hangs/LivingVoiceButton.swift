//
//  LivingVoiceButton.swift
//  Hangs
//
//  #257.1 (founder 2026-12-08, live reference
//  docs/design/variants/issue-257-living-voice-buttons.html): a voice command
//  that shows it is listening. A soft pastel orb lives UNDER the word, clipped
//  inside the button; light runs along the word ("say me"); the orb follows the
//  voice level; while the phone recognises its command the orb itself spreads
//  over the whole button (no bar, no edge; eased, because recognition progress
//  arrives in jumps) and flashes mint once it is recognised. Nothing glows outside.
//  Reduce Motion: everything stands still (still orb, no light, spread jumps).
//
//  Wired into the quiz screen in #257.2; Home follows in #257.3.
//

import SwiftUI

struct LivingVoiceButton: View {
    let title: LocalizedStringKey
    /// VoiceOver's name when the printed word is a short form of it.
    var accessibilityTitle: LocalizedStringKey?
    var role: LivingVoiceButtonRole = .primary
    var hue: LivingVoiceButtonHue = .green
    var state: LivingVoiceButtonState = .idle
    /// Live voice level 0…1; only moves the orb while the button listens.
    var level: Double = 0
    /// Secondary on a white card gets a light grey body, or it vanishes on the card.
    var onCard: Bool = false
    var height: CGFloat = 56
    /// #257.2: seconds left, drawn small UNDER the word (never over it), so the
    /// think window counts down inside the button that opens the mic.
    var countdown: Int?
    /// Stand still even when the system allows motion: the pixel snapshots need a fixed orb.
    var forceStill = false
    let action: () -> Void

    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    @Environment(\.colorScheme) private var colorScheme
    @State private var orb = OrbBox()
    @State private var pop: CGFloat = 1

    private var reduceMotion: Bool { systemReduceMotion || forceStill }

    var body: some View {
        // a11y-id: call-site
        Button(action: action) {
            ZStack {
                Capsule().fill(bodyColor)
                TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !state.animates(reduceMotion: reduceMotion))) { context in
                    let time = context.date.timeIntervalSinceReferenceDate
                    ZStack {
                        if state.showsOrb { orbCanvas(at: time) }
                        label(at: time)
                    }
                }
            }
            .frame(minHeight: height)
            // The capsule body is greedy: without this a button in a flexible stack stretches to fill it.
            .fixedSize(horizontal: false, vertical: true)
            .clipShape(Capsule())
            .contentShape(Capsule())
            .scaleEffect(pop)
            .opacity(state == .disabled ? 0.4 : 1)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.2), value: state.flashesRecognized)
        }
        .buttonStyle(.plain)
        .disabled(state == .disabled)
        .onChange(of: state.showsOrb) { _, shows in
            // A returning orb starts at rest, not at the spread the last recognition left behind.
            if !shows { orb.dynamics = OrbDynamics() }
        }
        .onChange(of: state.flashesRecognized) { _, flashing in
            guard flashing, !reduceMotion else { return }
            withAnimation(.easeOut(duration: 0.12)) { pop = 1.05 } completion: {
                withAnimation(.spring(duration: 0.3, bounce: 0.3)) { pop = 1 }
            }
        }
        .accessibilityLabel(Text(accessibilityTitle ?? title))
        // Same words the listening bar spoke for its countdown.
        .accessibilityValue(countdown.map { Text("\($0) seconds left") } ?? Text(verbatim: ""))
    }

    // MARK: Colours

    private var bodyColor: Color {
        if state.flashesRecognized { return Theme.Hangs.VoiceOrb.recognized }
        switch role {
        case .primary: return Theme.Hangs.Colors.action
        case .secondary: return onCard ? Theme.Hangs.Colors.bgInset : Theme.Hangs.Colors.bgCard
        }
    }

    private var textColor: Color {
        if state.flashesRecognized { return Theme.Hangs.VoiceOrb.onRecognized }
        return role == .primary ? Theme.Hangs.Colors.textOnAction : Theme.Hangs.Colors.ink
    }

    /// Ink body in light mode only; the primary is light in dark mode.
    private var bodyIsDark: Bool { role == .primary && colorScheme == .light }

    // MARK: Layers

    private func label(at time: TimeInterval) -> some View {
        VStack(spacing: 0) {
            Text(title)
                .font(.system(role == .primary ? .body : .subheadline, weight: .heavy))
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .foregroundStyle(wordStyle(at: time))
            if let countdown {
                Text(verbatim: "\(countdown) s")
                    .font(.system(.caption2, design: .rounded, weight: .semibold).monospacedDigit())
                    .foregroundStyle(textColor.opacity(0.74))
                    .accessibilityHidden(true)
            }
        }
        .padding(.horizontal, role == .primary ? 28 : 20)
    }

    /// Solid word, or (while listening) a dimmed word with one bright band running over it.
    private func wordStyle(at time: TimeInterval) -> AnyShapeStyle {
        guard state.sweepsWord, !reduceMotion else { return AnyShapeStyle(textColor) }
        let t = -0.3 + 1.6 * (time / 2.8).truncatingRemainder(dividingBy: 1)
        let dim = textColor.opacity(0.74)
        return AnyShapeStyle(LinearGradient(
            stops: [.init(color: dim, location: 0), .init(color: dim, location: 0.4),
                    .init(color: textColor, location: 0.5),
                    .init(color: dim, location: 0.6), .init(color: dim, location: 1)],
            startPoint: UnitPoint(x: t - 0.6, y: 0.5),
            endPoint: UnitPoint(x: t + 0.6, y: 0.5)
        ))
    }

    private func orbCanvas(at time: TimeInterval) -> some View {
        let animating = state.animates(reduceMotion: reduceMotion)
        let target = state.spreadTarget
        if animating { orb.dynamics.step(at: time, level: level, listening: true, spreadTarget: target) }
        let phase = animating ? orb.dynamics.phase : 0.8
        let energy = animating ? orb.dynamics.energy : OrbDynamics.stillEnergy
        // Reduce Motion: no easing, the spread jumps to the newest value.
        let p = animating ? orb.dynamics.spread : target
        let colors = hue.colors
        let baseAlpha = bodyIsDark ? 0.38 : 0.46
        return Canvas { context, size in
            for i in 0 ..< 5 {
                let a = phase * (0.55 + 0.13 * Double(i)) + Double(i) * 2.1
                let spread = (0.05 + 0.3 * energy) * (1 - p) + p * 0.48
                let center = CGPoint(x: size.width / 2 + cos(a) * size.width * spread,
                                     y: size.height / 2 + sin(a * 1.3) * size.height * 0.28)
                let radius = size.height * (0.5 + 0.6 * energy) + p * size.width * 0.4
                let alpha = baseAlpha * (0.7 + 0.3 * energy) + p * 0.1
                let color = colors[i % colors.count]
                let gradient = Gradient(stops: [
                    .init(color: color.opacity(alpha), location: 0),
                    .init(color: color.opacity(alpha * 0.55), location: 0.55),
                    .init(color: color.opacity(0), location: 1),
                ])
                context.fill(
                    Path(ellipseIn: CGRect(x: center.x - radius, y: center.y - radius, width: 2 * radius, height: 2 * radius)),
                    with: .radialGradient(gradient, center: center, startRadius: 0, endRadius: radius)
                )
            }
        }
        .allowsHitTesting(false)
    }
}

/// Holds the orb's smoothed motion between frames. A reference type on purpose:
/// it is stepped while a frame is built, which must not invalidate the view.
@MainActor
private final class OrbBox {
    var dynamics = OrbDynamics()
}
