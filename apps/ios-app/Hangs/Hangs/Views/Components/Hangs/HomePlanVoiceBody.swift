//
//  HomePlanVoiceBody.swift
//  Hangs
//
//  #256 voice-only limit (founder 2026-12-03): on the voice-only model the
//  plan card counts voice answers instead of questions, because tapped and
//  typed answers have no limit. Same card shape for free and Trubbo Plus:
//  the voice answers left, the monthly limit with the reset, and one line
//  saying that tapping and typing stay unlimited.
//

import SwiftUI

struct HomePlanVoiceBody<Pill: View, Link: View>: View {
    let remaining: Int
    let limit: Int
    let isPlus: Bool
    let hasCredits: Bool
    let reset: String
    @ViewBuilder let pill: Pill
    @ViewBuilder let link: Link

    var body: some View {
        VStack(alignment: .leading, spacing: HomePlanCardMetrics.rowGap) {
            HomePlanHeadLine {
                title
            } pill: {
                pill
            } link: {
                link
            }
            HomePlanMeterRow(meter: HomePlanMeter(segments: [.init(color: meterColor, fraction: fraction)])) {
                Text(meta)
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .accessibilityIdentifier("home.planVoiceMeta")
            }
            Text("Tapping and typing are unlimited.")
                .font(.hangsCaption)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .accessibilityIdentifier("home.planVoiceUnlimited")
        }
    }

    @ViewBuilder private var title: some View {
        if remaining > 0 {
            Text(Self.title(remaining: remaining))
                .lineLimit(1)
                .minimumScaleFactor(0.6)
                .accessibilityIdentifier("home.planVoiceTitle")
        } else {
            Text("Voice answers for this month are used up")
                .font(.hangsBodyLG)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .accessibilityIdentifier("home.planVoiceTitle")
        }
    }

    private var meterColor: Color {
        isPlus ? Theme.Hangs.Colors.ink : Theme.Hangs.Colors.accentPrimary
    }

    private var fraction: Double {
        guard limit > 0 else { return 0 }
        return min(1, Double(remaining) / Double(limit))
    }

    /// "of 100 · resets in 3 days". The remaining count already holds the pack
    /// credits, so with credits the limit would read wrong ("140 of 100"):
    /// say instead that credits never expire, as the question card does.
    private var meta: String {
        if hasCredits {
            return String(
                localized: "\(reset) · credits never expire",
                bundle: .interface, locale: .interface,
                comment: "Home plan card meta when a free user also holds pack credits: reset countdown plus that credits don't expire"
            )
        }
        if isPlus {
            // Grouped (1 000) and its own key: sk/cs read "z tisíc" here but
            // "zo sto" / "ze sta" for the free limit below.
            return String(
                localized: "of \(limit.formatted(.number.locale(.interface))) · \(reset)",
                bundle: .interface, locale: .interface,
                comment: "Plan card on the voice-only limit, Trubbo Plus: the monthly voice-answer limit (about 1,000) and the reset countdown"
            )
        }
        return String(
            localized: "of \(limit) · \(reset)",
            bundle: .interface, locale: .interface,
            comment: "Plan card on the voice-only limit, free plan: the monthly voice-answer limit (about 100) and the reset countdown"
        )
    }

    /// "87 voice answers" with the count in the card's title type and the
    /// words in the caption type, the shape of the question counter.
    static func title(remaining: Int) -> AttributedString {
        var text = AttributedString(
            localized: "\(remaining) voice answers",
            bundle: .interface, locale: .interface,
            comment: "Plan card on the voice-only limit: voice answers left this month (pack credits included)"
        )
        text.font = .hangsBodyLG
        text.foregroundColor = Theme.Hangs.Colors.muted
        // The interpolated count is grouped by the interface locale (1 000).
        if let number = text.range(of: remaining.formatted(.number.locale(.interface))) ?? text.range(of: String(remaining)) {
            text[number].font = .hangsTitle.monospacedDigit()
            text[number].foregroundColor = Theme.Hangs.Colors.ink
        }
        return text
    }
}
