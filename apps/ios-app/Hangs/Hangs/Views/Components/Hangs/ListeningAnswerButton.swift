//
//  ListeningAnswerButton.swift
//  Hangs
//
//  #257 (founder 2026-12-10, approved mockup "recording r1"): while the player's
//  answer is recorded, the Answer button's place becomes ONE full-width recording
//  surface in the answer-mic pink, with bars that follow the real microphone level
//  (newest on the right) and the existing "Listening…" word. Tapping it ends the
//  recording. The spoken-command buttons beside it are not drawn meanwhile (the
//  owner's job), so recording never looks like command listening.
//  Reduce Motion: the bars stand still.
//

import SwiftUI

struct ListeningAnswerButton: View {
    @ObservedObject var level: RecordingInputLevel
    var height: CGFloat = 56
    /// Stand still even when the system allows motion (pixel snapshots).
    var forceStill = false
    /// A recording-time hint (didn't catch / spelling) shown in place of the word
    /// "Listening…" (founder 2026-12-11). The bar keeps its size either way.
    var hint: QuestionVoiceNote?
    let action: () -> Void

    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    @State private var history = LevelHistory()

    private var reduceMotion: Bool { systemReduceMotion || forceStill }

    var body: some View {
        // a11y-id: call-site (the owner sets question.stop)
        Button(action: action) {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                stopGlyph
                label
                    .font(.system(.body, weight: .heavy))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .layoutPriority(1)
                    .accessibilityIdentifier("question.stop.label")
                bars
            }
            .foregroundStyle(Theme.Hangs.Colors.textOnAccent)
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .frame(maxWidth: .infinity, minHeight: height)
            .fixedSize(horizontal: false, vertical: true)
            .background(Capsule().fill(Theme.Hangs.Colors.listenStrong))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        // Still the button that ends the recording: its name is the status word (after the hint, if any).
        .accessibilityLabel(accessibilityName)
    }

    private var label: Text { hint?.text ?? Text("Listening…") }

    /// The hint is read first, then what the button is: "Didn't catch that. Listening…".
    private var accessibilityName: Text {
        guard let hint else { return Text("Listening…") }
        return hint.text + Text(". ") + Text("Listening…")
    }

    /// A rounded square on a soft disc: the stop sign, decorative (the button is the control).
    private var stopGlyph: some View {
        Circle()
            .fill(Theme.Hangs.Colors.textOnAccent.opacity(0.22))
            .frame(width: Metrics.glyphDisc, height: Metrics.glyphDisc)
            .overlay(
                RoundedRectangle(cornerRadius: Metrics.glyphCorner)
                    .fill(Theme.Hangs.Colors.textOnAccent)
                    .frame(width: Metrics.glyphSquare, height: Metrics.glyphSquare)
            )
            .accessibilityHidden(true)
    }

    private var bars: some View {
        TimelineView(.animation(minimumInterval: LevelHistory.interval, paused: reduceMotion)) { context in
            let heights = reduceMotion
                ? LevelBars.stillHeights(count: Metrics.barCount)
                : history.step(at: context.date, level: level.level, count: Metrics.barCount)
            Canvas { gc, size in
                LevelBars.draw(heights, in: &gc, size: size, gap: Metrics.barGap)
            }
        }
        .frame(height: Metrics.barsHeight)
        // A long hint takes most of the bar; the level bars keep a floor of width.
        .frame(minWidth: Metrics.barsMinWidth, maxWidth: .infinity)
        .accessibilityHidden(true)
    }

    private enum Metrics {
        static let glyphDisc: CGFloat = 30
        static let glyphSquare: CGFloat = 12
        static let glyphCorner: CGFloat = 3
        static let barCount = 26
        static let barGap: CGFloat = 3
        static let barsHeight: CGFloat = 30
        static let barsMinWidth: CGFloat = 60
    }
}

/// The last seconds of mic level, one sample per frame. A reference type on
/// purpose: it is stepped while a frame is drawn, which must not invalidate the view.
@MainActor
final class LevelHistory {
    static let interval: TimeInterval = 0.045
    private var samples: [Double] = []
    private var lastStep: Date?

    /// Adds a sample when a frame interval has passed; returns bar heights (0…1), newest last.
    func step(at date: Date, level: Double, count: Int) -> [Double] {
        if lastStep.map({ date.timeIntervalSince($0) >= Self.interval * 0.9 }) ?? true {
            lastStep = date
            samples.append(min(1, max(0, level)))
            if samples.count > count { samples.removeFirst(samples.count - count) }
        }
        return LevelBars.heights(history: samples, count: count)
    }
}

/// Pure bar geometry, so the level to bars mapping can be asserted without drawing.
enum LevelBars {
    /// Minimum bar, as a share of the full height: a quiet mic still shows a row of dots.
    static let floor = 0.1

    /// Heights 0…1 for `count` bars, the newest sample on the right; missing history is quiet.
    static func heights(history: [Double], count: Int) -> [Double] {
        let padded = Array(repeating: 0.0, count: max(0, count - history.count)) + history.suffix(count)
        return padded.map { floor + (1 - floor) * min(1, max(0, $0)) }
    }

    /// Reduce Motion: a fixed, calm profile (no level, no movement).
    static func stillHeights(count: Int) -> [Double] {
        (0 ..< count).map { floor + 0.3 * (0.55 + 0.45 * abs(sin(Double($0) * 1.9))) }
    }

    static func draw(_ heights: [Double], in context: inout GraphicsContext, size: CGSize, gap: CGFloat, minBarWidth: CGFloat = 3) {
        // Narrow room (a long hint beside the bars): draw only the newest bars that fit.
        let fit = max(1, Int((size.width + gap) / (minBarWidth + gap)))
        let heights = Array(heights.suffix(fit))
        guard !heights.isEmpty else { return }
        let width = (size.width - gap * CGFloat(heights.count - 1)) / CGFloat(heights.count)
        for (i, value) in heights.enumerated() {
            let h = max(3, size.height * value)
            let rect = CGRect(x: CGFloat(i) * (width + gap), y: (size.height - h) / 2, width: width, height: h)
            context.fill(Path(roundedRect: rect, cornerRadius: min(width / 2, 1.5)), with: .color(.white.opacity(0.95)))
        }
    }
}
