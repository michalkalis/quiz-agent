//
//  StartSetupView.swift
//  Hangs
//
//  #253 — the start setup before Home (founder 2026-11-29/30, reworked
//  2026-12-01, see docs/issues/issue-253-start-setup-and-quick-timing.md):
//  one question per screen, nothing picked in advance. "Skip" in the top
//  bar (founder 2026-12-02) leaves it on any question, with the settings as
//  they were.
//  A tap on an answer slides to the next question (the last one finishes);
//  a swipe goes back, and forward only to a question already reached.
//  VoiceOver goes back through the question's "Back" action.
//

import SwiftUI

struct StartSetupView: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var flow: StartSetupFlow

    /// The answers "Who's playing?" offers now; they can change while the
    /// setup is up (the family topics and the server switches load late).
    let whoOptions: [StartSetupFlow.Who]
    let onSkip: (StartSetupFlow.Step) -> Void
    let onFinish: (StartSetupFlow.Picks) -> Void

    init(
        whoOptions: [StartSetupFlow.Who],
        flow: StartSetupFlow = StartSetupFlow(),
        onSkip: @escaping (StartSetupFlow.Step) -> Void,
        onFinish: @escaping (StartSetupFlow.Picks) -> Void
    ) {
        var initial = flow
        initial.whoOptions = whoOptions
        _flow = State(initialValue: initial)
        self.whoOptions = whoOptions
        self.onSkip = onSkip
        self.onFinish = onFinish
    }

    var body: some View {
        VStack(spacing: 0) {
            // The setup has no navigation bar; its top bar is the brand row,
            // so "Skip" is a plain system text action at its trailing end.
            HangsBrandRow {
                Button("Skip", action: skip)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .frame(minHeight: 44)
                    .contentShape(.rect)
                    .accessibilityIdentifier("setup.skip")
            }
            // The pager holds only the reachable questions, so a swipe can go
            // back to any of them and never past one without an answer.
            TabView(selection: Binding(get: { flow.step }, set: show)) {
                ForEach(flow.reachableSteps, id: \.self) { step in
                    ScrollView {
                        page(step)
                            .padding(.horizontal, Theme.Hangs.Spacing.md)
                            .padding(.vertical, Theme.Hangs.Spacing.lg)
                    }
                    .scrollBounceBehavior(.basedOnSize)
                    .scrollIndicators(.hidden)
                    .tag(step)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            pageDots
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .onChange(of: whoOptions) { _, options in flow.whoOptions = options }
        // A container of its own, so the id does not cover the rows' ids.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("setup.root")
    }

    @ViewBuilder
    private func page(_ step: StartSetupFlow.Step) -> some View {
        switch step {
        case .who: whoStep
        case .age: ageStep
        case .pace: paceStep
        case .sound: soundStep
        }
    }

    private var whoStep: some View {
        step("Who's playing?", identifier: "setup.who") {
            ForEach(flow.whoOptions, id: \.self) { who in
                StartSetupOptionRow(title: who.title, detail: who.detail, tags: who.tags, image: who.image, isSelected: flow.who == who) {
                    move { $0.pick(who) }
                }
                .accessibilityIdentifier("setup.who.\(who.rawValue)")
            }
        }
    }

    /// With kids: the same age bands and storage as Home's Vek (founder
    /// 2026-12-01). Working title until the founder's copy comes.
    private var ageStep: some View {
        step("How old are the kids?", identifier: "setup.age") {
            ForEach(FamilyBand.allCases, id: \.self) { band in
                StartSetupOptionRow(
                    title: Text(verbatim: band.label),
                    detail: Text(band.summary),
                    isSelected: flow.band == band
                ) { move { $0.pick(band) } }
                    .accessibilityLabel(Text(band.spokenLabel))
                    .accessibilityValue(Text(band.summary))
                    .accessibilityIdentifier("setup.age.\(band.rawValue)")
            }
        }
    }

    /// No tags here: the founder found them forced on this question.
    private var paceStep: some View {
        step("How do you want to play?", identifier: "setup.pace") {
            StartSetupOptionRow(
                title: "Timed",
                detail: "You get a few seconds to answer, then the next question comes.",
                image: Image(.setupTimed),
                isSelected: flow.pace == .fast
            ) { move { $0.pick(StartSetupFlow.Pace.fast) } }
                .accessibilityIdentifier("setup.pace.fast")
            StartSetupOptionRow(
                title: "Relaxed",
                detail: "After each answer you find out why.",
                image: Image(.setupRelaxed),
                isSelected: flow.pace == .explained
            ) { move { $0.pick(StartSetupFlow.Pace.explained) } }
                .accessibilityIdentifier("setup.pace.explained")
        }
    }

    private var soundStep: some View {
        step("Audio mode", identifier: "setup.sound") {
            StartSetupOptionRow(
                title: "Audio mode: on",
                detail: "The app reads the questions and you answer by voice, hands free. You can still pick or type an answer.",
                tags: [.inTheCar, .whileCooking, .onAWalk],
                image: Image(.setupVoice),
                isSelected: flow.sound == .voice
            ) { move { $0.pick(StartSetupFlow.Sound.voice) } }
                .accessibilityIdentifier("setup.sound.voice")
            StartSetupOptionRow(
                title: "Audio mode: off",
                detail: "The app stays silent. You read the question and pick or type the answer.",
                tags: [.onPublicTransport, .whenOthersSleep],
                image: Image(.setupQuiet),
                isSelected: flow.sound == .quiet
            ) { move { $0.pick(StartSetupFlow.Sound.quiet) } }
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
                .accessibilityActions {
                    if flow.canGoBack {
                        Button("Back", action: goBack)
                            .accessibilityIdentifier("setup.back")
                    }
                }
                .padding(.bottom, Theme.Hangs.Spacing.xs)
            options()
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier(identifier)
    }

    @ViewBuilder
    private var pageDots: some View {
        if flow.steps.count > 1 {
            HangsPageIndicator(
                pageCount: flow.steps.count,
                currentPage: flow.stepIndex,
                activeColor: Theme.Hangs.Colors.ink,
                inactiveColor: Theme.Hangs.Colors.track
            )
            .accessibilityIdentifier("setup.steps")
            .padding(.vertical, Theme.Hangs.Spacing.md)
        }
    }

    /// The pager slides to a new page; with Reduce Motion it just changes.
    private var stepAnimation: Animation? {
        reduceMotion ? nil : .easeInOut(duration: 0.3)
    }

    /// A tap on an answer: the flow picks it and slides on, or finishes.
    private func move(_ change: (inout StartSetupFlow) -> StartSetupFlow.Picks?) {
        var next = flow
        let picks = change(&next)
        withAnimation(stepAnimation) { flow = next }
        if let picks { onFinish(picks) }
    }

    private func show(_ step: StartSetupFlow.Step) {
        flow.show(step)
    }

    private func skip() {
        onSkip(flow.step)
    }

    /// VoiceOver's way back (the swipe is the pager's own).
    private func goBack() {
        withAnimation(stepAnimation) { flow.goBack() }
    }
}

private extension StartSetupFlow.Who {
    var title: LocalizedStringKey {
        switch self {
        case .thisPhone: "Classic game"
        case .kids: "With kids"
        case .multiplayer: "Multiplayer"
        }
    }

    var detail: LocalizedStringKey {
        switch self {
        case .thisPhone: "One phone for you or the whole group."
        case .kids: "Easier questions and topics kids enjoy."
        case .multiplayer: "Everyone answers on their own phone."
        }
    }

    var image: Image {
        switch self {
        case .thisPhone: Image(.setupClassic)
        case .kids: Image(.setupKids)
        case .multiplayer: Image(.setupMultiplayer)
        }
    }

    /// When it fits (founder 2026-12-01).
    var tags: [StartSetupTag] {
        switch self {
        case .thisPhone: [.inTheCar, .withFriendsAtTheTable]
        case .kids: [.onTheCouch, .inTheCar]
        case .multiplayer: [.inOneRoom, .fromAfar]
        }
    }
}

#if DEBUG
    #Preview {
        StartSetupView(whoOptions: StartSetupFlow.Who.allCases, onSkip: { _ in }) { _ in }
    }
#endif
