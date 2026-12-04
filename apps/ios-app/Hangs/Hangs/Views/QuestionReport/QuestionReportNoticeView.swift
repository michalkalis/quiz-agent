//
//  QuestionReportNoticeView.swift
//  Hangs
//
//  #255 (founder 2026-12-02): after Send, a short thank-you that disappears by
//  itself; nothing to close. The same quiet line carries the outbox's other
//  notes (sent later, daily limit). It slides down from the top and fades;
//  with Reduce Motion it only fades. Taps pass through it to the quiz.
//

import SwiftUI

/// Hosts the outbox's notice over the app (ContentView's overlay).
struct QuestionReportNoticeHost: View {
    @ObservedObject var outbox: QuestionReportOutbox
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        ZStack {
            if let notice = outbox.notice {
                QuestionReportNoticeView(notice: notice)
                    .id(notice)
                    .transition(reduceMotion ? .opacity : .move(edge: .top).combined(with: .opacity))
            }
        }
        .frame(maxWidth: .infinity, alignment: .top)
        .animation(reduceMotion ? .easeInOut(duration: 0.2) : .smooth(duration: 0.35), value: outbox.notice)
        .allowsHitTesting(false)
        .onChange(of: outbox.notice) { _, notice in
            guard let notice else { return }
            AccessibilityNotification.Announcement(notice.message).post()
        }
    }
}

struct QuestionReportNoticeView: View {
    let notice: QuestionReportNotice

    var body: some View {
        Label {
            Text(notice.textKey)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .fixedSize(horizontal: false, vertical: true)
        } icon: {
            Image(systemName: notice.isThanks ? "checkmark.circle.fill" : "clock")
                .foregroundStyle(notice.isThanks ? Theme.Hangs.Colors.ink : Theme.Hangs.Colors.muted)
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.vertical, Theme.Hangs.Spacing.sm)
        .background(Theme.Hangs.Colors.bgCard, in: Capsule())
        .overlay(Capsule().strokeBorder(Theme.Hangs.Colors.hairline, lineWidth: 1))
        .padding(.horizontal, Theme.Hangs.Spacing.lg)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("report.notice")
    }
}
