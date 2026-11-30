//
//  StartSetupView.swift
//  Hangs
//
//  #253 — the start setup before Home (founder 2026-11-29/30, texts after two
//  copy reviews in docs/issues/issue-253-start-setup-and-quick-timing.md):
//  one question per screen, nothing picked in advance, Next only after a
//  pick, no close and no skip. Calm like the onboarding: the brand row, the
//  question, its answers, the step dots and one button.
//

import SwiftUI

struct StartSetupView: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var flow: StartSetupFlow

    /// The answers "Who's playing?" offers now; they can change while the
    /// setup is up (the family topics and the server switches load late).
    let whoOptions: [StartSetupFlow.Who]
    let onFinish: (StartSetupFlow.Picks) -> Void

    init(
        whoOptions: [StartSetupFlow.Who],
        flow: StartSetupFlow = StartSetupFlow(),
        onFinish: @escaping (StartSetupFlow.Picks) -> Void
    ) {
        var initial = flow
        initial.whoOptions = whoOptions
        _flow = State(initialValue: initial)
        self.whoOptions = whoOptions
        self.onFinish = onFinish
    }

    var body: some View {
        VStack(spacing: 0) {
            HangsBrandRow()
            ScrollView {
                question
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
                    .padding(.vertical, Theme.Hangs.Spacing.lg)
            }
            .scrollBounceBehavior(.basedOnSize)
            .scrollIndicators(.hidden)
            bottomControls
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .animation(reduceMotion ? nil : .easeInOut(duration: 0.25), value: flow.step)
        .onChange(of: whoOptions) { _, options in flow.whoOptions = options }
        // A container of its own, so the id does not cover the button's.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("setup.root")
    }

    @ViewBuilder
    private var question: some View {
        switch flow.step {
        case .who: whoStep
        case .pace: paceStep
        case .sound: soundStep
        }
    }

    private var whoStep: some View {
        step("Who's playing?", identifier: "setup.who") {
            ForEach(flow.whoOptions, id: \.self) { who in
                StartSetupOptionRow(title: who.title, detail: who.detail, isSelected: flow.who == who) {
                    flow.pick(who)
                }
                .accessibilityIdentifier("setup.who.\(who.rawValue)")
            }
        }
    }

    private var paceStep: some View {
        step("Fast or with explanations?", identifier: "setup.pace") {
            StartSetupOptionRow(
                title: "Fast",
                detail: "Question after question, score at the end",
                isSelected: flow.pace == .fast
            ) { flow.pick(StartSetupFlow.Pace.fast) }
                .accessibilityIdentifier("setup.pace.fast")
            StartSetupOptionRow(
                title: "With explanations",
                detail: "After each question you learn why",
                isSelected: flow.pace == .explained
            ) { flow.pick(StartSetupFlow.Pace.explained) }
                .accessibilityIdentifier("setup.pace.explained")
        }
    }

    private var soundStep: some View {
        step("By voice or quietly?", identifier: "setup.sound") {
            StartSetupOptionRow(
                title: "By voice",
                detail: "You listen and answer out loud",
                isSelected: flow.sound == .voice
            ) { flow.pick(StartSetupFlow.Sound.voice) }
                .accessibilityIdentifier("setup.sound.voice")
            StartSetupOptionRow(
                title: "Quietly",
                detail: "You read and type, no sound",
                isSelected: flow.sound == .quiet
            ) { flow.pick(StartSetupFlow.Sound.quiet) }
                .accessibilityIdentifier("setup.sound.quiet")
        }
    }

    private func step(
        _ title: LocalizedStringKey,
        identifier: String,
        @ViewBuilder options: () -> some View
    ) -> some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.sm) {
            Text(title)
                .font(.hangsTitle)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .hangsHeadlineFit()
                .frame(maxWidth: .infinity, alignment: .leading)
                .accessibilityAddTraits(.isHeader)
                .padding(.bottom, Theme.Hangs.Spacing.xs)
            options()
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier(identifier)
    }

    private var bottomControls: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            if flow.steps.count > 1 {
                HangsPageIndicator(
                    pageCount: flow.steps.count,
                    currentPage: flow.stepIndex,
                    activeColor: Theme.Hangs.Colors.ink,
                    inactiveColor: Theme.Hangs.Colors.track
                )
                .accessibilityIdentifier("setup.steps")
            }
            HangsPrimaryButton(title: flow.isLastStep ? "Done" : "Next") {
                advance()
            }
            .disabled(!flow.canContinue)
            .accessibilityIdentifier("setup.next")
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.bottom, Theme.Hangs.Spacing.sm)
    }

    private func advance() {
        if let picks = flow.advance() { onFinish(picks) }
    }
}

private extension StartSetupFlow.Who {
    var title: LocalizedStringKey {
        switch self {
        case .thisPhone: "This phone"
        case .kids: "With kids"
        case .multiplayer: "Multiplayer"
        }
    }

    var detail: LocalizedStringKey {
        switch self {
        case .thisPhone: "You play, with people around if you like"
        case .kids: "You answer, the kids guess along with you."
        case .multiplayer: "Everyone answers on their own phone."
        }
    }
}

#if DEBUG
    #Preview {
        StartSetupView(whoOptions: StartSetupFlow.Who.allCases) { _ in }
    }
#endif
