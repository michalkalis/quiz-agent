//
//  HomePlanVoiceBody.swift
//  Hangs
//
//  #256 voice-only limit (founder 2026-12-03): on the voice-only model the
//  plan card counts voice answers instead of questions, because tapped and
//  typed answers have no limit. Founder 2026-12-04: a compact card without
//  the meter, two lines for free and Trubbo Plus alike: "87/100 voice
//  answers" beside the link, then the reset and that tapping and typing stay
//  unlimited in small type.
//

import SwiftUI

struct HomePlanVoiceBody<Pill: View, Link: View>: View {
    let remaining: Int
    let limit: Int
    let hasCredits: Bool
    let reset: String
    @ViewBuilder let pill: Pill
    @ViewBuilder let link: Link

    var body: some View {
        VStack(alignment: .leading, spacing: HomePlanCardMetrics.compactLineGap) {
            // Like `HomePlanHeadLine`, plus a step that drops the status pill
            // before the count and the link leave their shared line.
            ViewThatFits(in: .horizontal) {
                HStack(alignment: .firstTextBaseline, spacing: Theme.Hangs.Spacing.xs) {
                    title
                    pill
                    Spacer(minLength: 0)
                    link
                }
                HStack(alignment: .firstTextBaseline, spacing: Theme.Hangs.Spacing.xs) {
                    title
                    Spacer(minLength: 0)
                    link
                }
                VStack(alignment: .leading, spacing: HomePlanCardMetrics.compactLineGap) {
                    title
                    HStack(alignment: .firstTextBaseline, spacing: Theme.Hangs.Spacing.xs) {
                        pill
                        Spacer(minLength: 0)
                        link
                    }
                }
            }
            Text(Self.meta(reset: reset, hasCredits: hasCredits))
                .font(.hangsCaption)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("home.planVoiceMeta")
        }
    }

    /// Wraps at large text instead of shrinking or cutting off.
    @ViewBuilder private var title: some View {
        if remaining > 0 {
            Text(Self.title(remaining: remaining, limit: limit, hasCredits: hasCredits))
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("home.planVoiceTitle")
        } else {
            Text("Voice answers for this month are used up")
                .font(.hangsBodyLG)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("home.planVoiceTitle")
        }
    }

    /// "Resets in 3 days · tapping and typing are unlimited". The remaining
    /// count already holds the pack credits, so with credits the line says
    /// that the pack's voice answers never expire instead, as the question card does. The reset
    /// phrase is shared with the question card, where it follows other text,
    /// so it starts lowercase; this line opens with it.
    static func meta(reset: String, hasCredits: Bool) -> String {
        let line = hasCredits
            ? String(
                localized: "\(reset) · pack answers never expire",
                bundle: .interface, locale: .interface,
                comment: "Plan card on the voice-only limit when the player holds Voice pack answers: reset countdown plus that the pack's voice answers don't expire"
            )
            : String(
                localized: "\(reset) · tapping and typing are unlimited",
                bundle: .interface, locale: .interface,
                comment: "Plan card on the voice-only limit, small second line: the reset countdown (\"resets in 3 days\") and that answers given by tapping or typing are not counted"
            )
        return line.prefix(1).uppercased(with: .interface) + line.dropFirst()
    }

    /// "87/100 voice answers" with the count emphasised. With pack credits the
    /// remaining count can pass the limit ("140/100" would read wrong), so the
    /// count stands alone: "140 voice answers".
    static func title(remaining: Int, limit: Int, hasCredits: Bool) -> AttributedString {
        let format = IntegerFormatStyle<Int>.number.locale(.interface)
        var text: AttributedString
        let count: String
        if hasCredits {
            text = AttributedString(
                localized: "\(remaining) voice answers",
                bundle: .interface, locale: .interface,
                comment: "Plan card on the voice-only limit: voice answers left this month (pack credits included)"
            )
            count = remaining.formatted(format)
        } else {
            // The fraction governs the noun: sk/cs/uk take the genitive
            // plural after any "N/M", so this is no plural variant.
            count = "\(remaining.formatted(format))/\(limit.formatted(format))"
            text = AttributedString(
                localized: "\(count) voice answers",
                bundle: .interface, locale: .interface,
                comment: "Plan card on the voice-only limit: voice answers left this month out of the monthly limit, e.g. 87/100. After the fraction use the genitive plural in sk/cs/uk."
            )
        }
        text.font = .hangsBodyLG
        text.foregroundColor = Theme.Hangs.Colors.muted
        if let number = text.range(of: count) ?? text.range(of: String(remaining)) {
            text[number].font = .hangsHeading.monospacedDigit()
            text[number].foregroundColor = Theme.Hangs.Colors.ink
        }
        return text
    }
}
