//
//  StartSetupView.swift
//  Hangs
//
//  #253 — the start setup before Home (founder 2026-11-29/30, reworked
//  2026-12-01 and 2026-12-02, see docs/issues/issue-253-start-setup-and-quick-timing.md):
//  one question per screen. "Skip" at the top right leaves it on any
//  question with the settings as they were; the button at the bottom moves
//  on ("Next", on the last question "Done"), as does a tap on an answer.
//  The first launch starts with nothing picked and carries the AI services
//  disclosure; a returning player finds the answers that play now picked.
//  "Audio mode: on" asks for the microphone right there when it never was.
//  A swipe goes back, and forward only to a question already reached.
//  VoiceOver goes back through the question's "Back" action.
//

import SwiftUI

struct StartSetupView: View {
    /// What the setup hands back to its host.
    struct Actions {
        var skip: (StartSetupFlow.Step) -> Void
        var finish: (StartSetupFlow.Picks) -> Void
        var stepViewed: (StartSetupFlow.Step) -> Void
        /// The first launch's first question was left: the disclosure on it is accepted.
        var disclosureAccepted: () -> Void
        var requestMicrophone: () async -> Bool

        /// Does nothing: previews and snapshots.
        static let inert = Actions(skip: { _ in }, finish: { _ in }, stepViewed: { _ in }, disclosureAccepted: {}) { true }
    }

    private enum Microphone {
        case notAsked, asking, refused
    }

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var flow: StartSetupFlow
    @State private var microphone: Microphone

    /// The answers "Who's playing?" offers now; they can change while the
    /// setup is up (the family topics and the server switches load late).
    let whoOptions: [StartSetupFlow.Who]
    /// The first launch: the setup is the onboarding.
    let isFirstLaunch: Bool
    /// The microphone was never asked for.
    let asksMicrophone: Bool
    let actions: Actions

    init(
        whoOptions: [StartSetupFlow.Who],
        flow: StartSetupFlow = StartSetupFlow(),
        isFirstLaunch: Bool = false,
        asksMicrophone: Bool = false,
        microphoneRefused: Bool = false,
        actions: Actions
    ) {
        var initial = flow
        initial.whoOptions = whoOptions
        _flow = State(initialValue: initial)
        _microphone = State(initialValue: microphoneRefused ? .refused : .notAsked)
        self.whoOptions = whoOptions
        self.isFirstLaunch = isFirstLaunch
        self.asksMicrophone = asksMicrophone
        self.actions = actions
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
                    .disabled(microphone == .asking)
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
            StartSetupBottomBar(
                note: note,
                pageCount: flow.steps.count,
                currentPage: flow.stepIndex,
                isLastStep: flow.isLastStep,
                canGoNext: flow.canGoNext,
                isAskingMicrophone: microphone == .asking,
                onNext: goNext
            )
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .onChange(of: whoOptions) { _, options in flow.whoOptions = options }
        .onChange(of: flow.step, initial: true) { old, new in stepChanged(from: old, to: new) }
        // A container of its own, so the id does not cover the rows' ids.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("setup.root")
    }

    private var note: StartSetupBottomBar.Note? {
        if isFirstLaunch, flow.stepIndex == 0 { return .aiDisclosure }
        guard flow.step == .sound else { return nil }
        if microphone == .refused { return .microphoneOff }
        return asksMicrophone ? .microphone : nil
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
            ) { pick(.voice) }
                .accessibilityIdentifier("setup.sound.voice")
            StartSetupOptionRow(
                title: "Audio mode: off",
                detail: "The app stays silent. You read the question and pick or type the answer.",
                tags: [.onPublicTransport, .whenOthersSleep],
                image: Image(.setupQuiet),
                isSelected: flow.sound == .quiet
            ) { pick(.quiet) }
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

    /// The pager slides to a new page; with Reduce Motion it just changes.
    private var stepAnimation: Animation? {
        reduceMotion ? nil : .easeInOut(duration: 0.3)
    }

    /// A tap on an answer: the flow picks it and slides on, or finishes.
    private func move(_ change: (inout StartSetupFlow) -> StartSetupFlow.Picks?) {
        var next = flow
        let picks = change(&next)
        withAnimation(stepAnimation) { flow = next }
        if let picks { actions.finish(picks) }
    }

    /// "Audio mode: on" with the microphone never asked for asks right here.
    private var asksBeforeVoice: Bool {
        asksMicrophone && microphone == .notAsked && flow.sound == .voice
    }

    private func pick(_ sound: StartSetupFlow.Sound) {
        flow.select(sound)
        if asksBeforeVoice {
            Task { await askMicrophone() }
        } else {
            move { $0.pick(sound) }
        }
    }

    private func goNext() {
        if flow.step == .sound, asksBeforeVoice {
            Task { await askMicrophone() }
        } else {
            move { $0.next() }
        }
    }

    /// Allowed: the setup finishes with audio on. Refused: audio off, the
    /// way to Settings, and "Done" finishes; the quiz can be played by typing.
    private func askMicrophone() async {
        microphone = .asking
        if await actions.requestMicrophone() {
            microphone = .notAsked
            move { $0.next() }
        } else {
            withAnimation(stepAnimation) { flow.select(.quiet) }
            microphone = .refused
        }
    }

    private func stepChanged(from old: StartSetupFlow.Step, to new: StartSetupFlow.Step) {
        actions.stepViewed(new)
        if isFirstLaunch, old != new, old == flow.steps.first { actions.disclosureAccepted() }
    }

    private func show(_ step: StartSetupFlow.Step) {
        flow.show(step)
    }

    private func skip() {
        actions.skip(flow.step)
    }

    /// VoiceOver's way back (the swipe is the pager's own).
    private func goBack() {
        withAnimation(stepAnimation) { flow.goBack() }
    }
}

#if DEBUG
    #Preview {
        StartSetupView(whoOptions: StartSetupFlow.Who.allCases, isFirstLaunch: true, actions: .inert)
    }
#endif
