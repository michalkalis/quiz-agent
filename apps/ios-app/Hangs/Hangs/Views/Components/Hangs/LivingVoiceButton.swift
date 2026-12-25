//
//  LivingVoiceButton.swift
//  Hangs
//
//  #257.1 (founder 2026-12-08, live reference
//  docs/design/variants/issue-257-living-voice-buttons.html): a voice command
//  that shows it is listening. A soft pastel orb lives UNDER the word, clipped
//  inside the button; light runs along the word ("say me"); the orb follows the
//  voice level; once its command is recognised the button floods mint for a
//  moment (founder 2026-12-10: no fill while the word is still being
//  recognised). Nothing glows outside. The answer time is not on the button
//  (it is the line on the question card). Reduce Motion: everything stands
//  still (still orb, no light).
//
//  Wired into the quiz screen in #257.2; Home follows in #257.3.
//

import SwiftUI

struct LivingVoiceButton: View {
    let title: LocalizedStringKey
    /// The word the player actually says, when it is shorter than the title ("Next" for
    /// "Next quiz"): shown in quotes while the command is live; idle shows `title`.
    var spokenTitle: LocalizedStringKey?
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
    /// Stand still even when the system allows motion: the pixel snapshots need a fixed orb.
    var forceStill = false
    /// False for a status word that is not itself a command ("Listening…"): no microphone, no quotes.
    var showsSpeakingCue = true
    /// #263 (founder 2026-12-14): the app is working on this button's behalf (an
    /// answer is graded, a skip loads). A spinner takes the word's place, the
    /// word stays in the layout unseen so the button keeps its size, and a tap
    /// does nothing. Not `.disabled`: that would grey the very spinner out. The text is for VoiceOver only; nil = not busy.
    var busyLabel: LocalizedStringKey?
    let action: () -> Void

    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    @Environment(\.colorScheme) private var colorScheme
    @State private var orb = OrbBox()
    @State private var pop: CGFloat = 1
    /// The mint flood of a matched command is over (`flashDuration` passed).
    @State private var floodOver = false

    /// The command matched and the flood is still on.
    private var flooding: Bool { state.flashesRecognized && !floodOver }

    private var reduceMotion: Bool { systemReduceMotion || forceStill }

    var body: some View {
        // a11y-id: call-site
        Button(action: { if busyLabel == nil { action() } }) {
            ZStack {
                Capsule().fill(bodyColor)
                TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !state.animates(reduceMotion: reduceMotion))) { context in
                    let time = context.date.timeIntervalSinceReferenceDate
                    ZStack {
                        if state.showsOrb { orbCanvas(at: time) }
                        label(at: time)
                            .opacity(busyLabel == nil ? 1 : 0)
                            .accessibilityHidden(busyLabel != nil)
                        if let busyLabel {
                            // About 1.5x the label's cap height, in the label's own colour:
                            // a driver must see it at a glance (founder 2026-12-14).
                            ProgressView()
                                .controlSize(.large)
                                .scaleEffect(0.8)
                                .tint(textColor)
                                .foregroundStyle(textColor)
                                .accessibilityLabel(Text(busyLabel))
                                .accessibilityIdentifier("question.processingIndicator")
                        }
                    }
                }
            }
            .frame(minHeight: height)
            // The capsule body is greedy: without this a button in a flexible stack stretches to fill it.
            .fixedSize(horizontal: false, vertical: true)
            .clipShape(Capsule())
            .contentShape(Capsule())
            .scaleEffect(pop)
            .opacity(state == .disabled && busyLabel == nil ? 0.4 : 1)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.1), value: flooding)
        }
        .buttonStyle(.plain)
        .disabled(state == .disabled && busyLabel == nil)
        .allowsHitTesting(busyLabel == nil)
        .onChange(of: state.showsOrb) { _, shows in
            // A returning orb starts at rest, not where the last listening left it.
            if !shows { orb.dynamics = OrbDynamics() }
        }
        .task(id: state.flashesRecognized) {
            floodOver = false
            // Pixel snapshots hold the flood; the owner's hold is longer than the flash.
            guard state.flashesRecognized, !forceStill else { return }
            try? await Task.sleep(for: LivingVoiceButtonState.flashDuration)
            floodOver = true
        }
        .onChange(of: state.flashesRecognized) { _, flashing in
            guard flashing, !reduceMotion else { return }
            withAnimation(.easeOut(duration: 0.12)) { pop = 1.05 } completion: {
                withAnimation(.spring(duration: 0.3, bounce: 0.3)) { pop = 1 }
            }
        }
        .accessibilityLabel(Text(busyLabel ?? accessibilityTitle ?? title))
    }

    // MARK: Colours

    private var bodyColor: Color {
        if flooding { return Theme.Hangs.VoiceOrb.recognized }
        switch role {
        case .primary: return Theme.Hangs.Colors.action
        case .secondary: return onCard ? Theme.Hangs.Colors.bgInset : Theme.Hangs.Colors.bgCard
        }
    }

    private var textColor: Color {
        if flooding { return Theme.Hangs.VoiceOrb.onRecognized }
        return role == .primary ? Theme.Hangs.Colors.textOnAction : Theme.Hangs.Colors.ink
    }

    /// Ink body in light mode only; the primary is light in dark mode.
    private var bodyIsDark: Bool { role == .primary && colorScheme == .light }

    // MARK: Layers

    private func label(at time: TimeInterval) -> some View {
        // The quote marks are one localized format ("Spoken word: %@": en “…”, sk/cs „…“, uk «…»).
        let cue = showsSpeakingCue && state.offersSpokenCommand
        // The microphone and the word are ONE text run (the icon is inline in it), so the
        // light that runs along the word (`wordStyle`) crosses both as one label. As
        // sibling views each would get its own gradient and the icon would sit flat.
        // VoiceOver reads the plain title (`accessibilityLabel`), never the symbol.
        let label: Text = cue
            ? Text("\(Image(systemName: "mic.fill")) \(Text("Spoken word: \(Text(spokenTitle ?? title))"))")
            : Text(title)
        return label
            .lineLimit(1)
            // The mic and quotes cost width: shrink further and pad less before ever clipping.
            .minimumScaleFactor(cue ? 0.5 : 0.7)
            .font(.system(role == .primary ? .body : .subheadline, weight: .heavy))
            .foregroundStyle(wordStyle(at: time))
            .padding(.horizontal, cue ? 12 : (role == .primary ? 28 : 20))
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
        if animating { orb.dynamics.step(at: time, level: level, listening: true) }
        let phase = animating ? orb.dynamics.phase : 0.8
        let energy = animating ? orb.dynamics.energy : OrbDynamics.stillEnergy
        let colors = hue.colors
        let baseAlpha = bodyIsDark ? 0.38 : 0.46
        return Canvas { context, size in
            for i in 0 ..< 5 {
                let a = phase * (0.55 + 0.13 * Double(i)) + Double(i) * 2.1
                let spread = 0.05 + 0.3 * energy
                let center = CGPoint(x: size.width / 2 + cos(a) * size.width * spread,
                                     y: size.height / 2 + sin(a * 1.3) * size.height * 0.28)
                let radius = size.height * (0.5 + 0.6 * energy)
                let alpha = baseAlpha * (0.7 + 0.3 * energy)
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
