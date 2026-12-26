//
//  QuickSkipNote.swift
//  Hangs
//
//  #224.8 (canvas D4): the note a quick quiz shows on the next question after
//  a skip, "Skipped, correct: 1989". Brief and non-blocking: it floats over the
//  question below the category chip and leaves by itself
//  (`QuizViewModel.quickSkipNote`); a tap or a short swipe dismisses it at once
//  (founder 2026-12-10).
//

import SwiftUI

struct QuickSkipNote: View {
    enum Message: Equatable {
        case skipped(correctAnswer: String)
        /// #267: the app left a sound question whose audio never loaded.
        case soundReplaced
    }

    let message: Message
    var onDismiss: () -> Void = {}

    init(correctAnswer: String, onDismiss: @escaping () -> Void = {}) {
        self.init(message: .skipped(correctAnswer: correctAnswer), onDismiss: onDismiss)
    }

    init(message: Message, onDismiss: @escaping () -> Void = {}) {
        self.message = message
        self.onDismiss = onDismiss
    }

    private var text: Text {
        switch message {
        case let .skipped(correctAnswer): Text("Skipped, correct: \(correctAnswer)")
        case .soundReplaced: Text("The sound didn't load, so here's another question.")
        }
    }

    private var identifier: String {
        switch message {
        case .skipped: "question.quickSkipNote"
        case .soundReplaced: "question.soundReplacedNote"
        }
    }

    var body: some View {
        text
            .font(.hangsLabel)
            .foregroundStyle(Theme.Hangs.Colors.ink)
            .lineLimit(2)
            // The note floats in a zero-height overlay: without this it is proposed
            // no height and a long answer is cut to one line.
            .fixedSize(horizontal: false, vertical: true)
            .multilineTextAlignment(.center)
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.xs)
            .background(
                // Two lines pinch a Capsule, so a rounded rectangle.
                RoundedRectangle(cornerRadius: Theme.Hangs.Radius.cardInner, style: .continuous)
                    .fill(Theme.Hangs.Colors.bgCard)
                    .strokeBorder(Theme.Hangs.Colors.hairline)
            )
            .hangsShadow(Theme.Hangs.Shadow.raised)
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .contentShape(Rectangle())
            .onTapGesture(perform: onDismiss)
            .gesture(DragGesture(minimumDistance: 12).onEnded { _ in onDismiss() })
            .accessibilityElement(children: .combine)
            .accessibilityAddTraits(.isButton)
            .accessibilityAction(named: "Dismiss", onDismiss)
            .accessibilityIdentifier(identifier)
    }
}

#if DEBUG
    #Preview {
        QuickSkipNote(correctAnswer: "1989")
            .padding()
            .background(Theme.Hangs.Colors.bg)
    }
#endif
