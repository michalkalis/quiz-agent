//
//  RoomQuestionCard.swift
//  Hangs
//
//  #224.4: the question card of a game together. It takes the room the
//  options leave free, shows no scroll bar and, like the solo screen, lets a
//  long question drift to its end at reading pace. As in solo, a short question
//  sits at the bottom of the card and the answer time is the line under it. The
//  host's card replays the question on a tap (solo's Repeat); the speaker for every player is in the top
//  bar since #249.4.
//

import SwiftUI

struct RoomQuestionCard: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    let question: Question
    let isHost: Bool
    /// Host: the phone may read the question again (reading is on, not playing).
    let canReplay: Bool
    /// Guest: the host's phone is reading the question aloud right now.
    let hostIsReading: Bool
    /// Set while the keyboard is up: on a small phone the card gives up height so
    /// that the top bar and the answer field stay on the screen, and a little
    /// more while the "paused" line is shown too.
    var typingHeight: TypingHeight?
    /// Seconds left and the whole window; nil hides the line but keeps its place.
    var answerTime: (seconds: Int, total: Int)?
    var isTimeFrozen = false
    let replay: () -> Void

    @State private var scroll = ScrollPosition()
    @State private var overflow: CGFloat = 0

    var body: some View {
        let identity = DeckIdentity(category: question.category, packId: nil)
        HangsDeckCard(
            style: identity.style,
            categoryName: identity.chipName,
            categoryIdentifier: "question.category",
            accessory: { accessory }
        ) {
            VStack(spacing: Theme.Hangs.Spacing.xs) {
                stem
                QuestionCountdownLine(
                    seconds: answerTime?.seconds ?? 0,
                    total: answerTime?.total ?? 0,
                    isFrozen: isTimeFrozen
                )
                .id(answerTime?.total)
                .opacity(answerTime == nil ? 0 : 1)
                .accessibilityHidden(answerTime == nil)
            }
        }
        .frame(minHeight: typingHeight?.rawValue ?? minHeight)
    }

    /// Larger text needs a taller card to show the same lines; the options
    /// under it scroll.
    private var minHeight: CGFloat {
        dynamicTypeSize.isAccessibilitySize ? Metrics.largeTextMinHeight : Metrics.minHeight
    }

    private var stem: some View {
        GeometryReader { geometry in
            ScrollView {
                Text(question.question)
                    .font(.hangsTitle)
                    .tracking(Metrics.tracking)
                    .dynamicTypeSize(...QuizTypeSize.questionCap)
                    .frame(maxWidth: .infinity, minHeight: geometry.size.height, alignment: .bottomLeading)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityIdentifier("question.text")
            }
            .scrollIndicators(.hidden)
            .scrollBounceBehavior(.basedOnSize)
            .scrollPosition($scroll)
            .onScrollGeometryChange(for: CGFloat.self) { geometry in
                max(0, geometry.contentSize.height - geometry.containerSize.height)
            } action: { _, new in
                overflow = new
            }
            .task(id: question.id) { await drift() }
            // a11y-id: the replay button in the card header is the accessible "read again"
            .onTapGesture { if isHost, canReplay { replay() } }
        }
    }

    @ViewBuilder
    private var accessory: some View {
        if isHost {
            // Solo's Repeat; the room does not listen for the word, so it is a tap.
            LivingVoiceButton(
                title: "Repeat",
                accessibilityTitle: "Read again",
                role: .secondary,
                hue: .violet,
                state: canReplay ? .idle : .disabled,
                onCard: true,
                height: Metrics.repeatHeight,
                action: replay
            )
            .fixedSize(horizontal: true, vertical: false)
            .accessibilityIdentifier("room.readAgain")
        } else if hostIsReading {
            hostReadingLabel
        }
    }

    private var hostReadingLabel: some View {
        Label("The host is reading aloud", systemImage: "speaker.wave.2")
            .font(.hangsCaption)
            .labelStyle(.titleAndIcon)
            .lineLimit(1)
            .minimumScaleFactor(Metrics.minScale)
            .accessibilityIdentifier("room.question.reading")
    }

    /// Same pacing as the solo screen: a beat on the top, then a slow drift.
    private func drift() async {
        scroll.scrollTo(edge: .top)
        guard !reduceMotion else { return }
        try? await Task.sleep(for: QuestionStemAutoScroll.readingBeat)
        guard !Task.isCancelled, overflow > 0 else { return }
        withAnimation(.linear(duration: QuestionStemAutoScroll.driftDuration(overflow: overflow))) {
            scroll.scrollTo(edge: .bottom)
        }
    }

    enum TypingHeight: CGFloat {
        case playing = 164
        case paused = 132
    }

    private enum Metrics {
        static let minHeight: CGFloat = 176
        static let largeTextMinHeight: CGFloat = 260
        static let minScale: CGFloat = 0.7
        static let repeatHeight: CGFloat = 32
        static let tracking: CGFloat = -0.4
    }
}
