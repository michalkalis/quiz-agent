//
//  ContentView.swift
//  Hangs
//
//  Main navigation and state management
//

import Combine
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var appState: AppState
    @StateObject private var viewModel: QuizViewModel
    // #111: owns the pushed-stack path for the root NavigationStack, replacing
    // the old broadcast-notification + identity-reset teardown bridge.
    @StateObject private var navModel = NavigationModel()
    /// #205: today's daily challenge for the Home card. Owned here so the
    /// card keeps its last state while a quiz runs.
    @StateObject private var dailyChallenge: DailyChallengeViewModel
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// The phone window's own phase (the car screen keeps the app active).
    @Environment(\.scenePhase) private var scenePhase
    // #58 §9 / #217.4: contextual sign-in sheet after every purchase (decision 10).
    @StateObject private var signInPrompt: SignInPromptCoordinator
    // #108C: keeps the screen awake for the duration of an active quiz.
    // Injectable so tests assert against a spy, never the real UIApplication.
    @State private var screenAwakeWriter = ScreenAwakeWriter()
    // #109: in-app feedback. Built at tap time with a screenshot of the
    // current screen + a snapshot of the quiz state; drives the feedback sheet.
    @State private var feedbackPresentation: FeedbackPresentation?
    /// #212: the game together on screen, nil when none.
    @State private var room: RoomViewModel?
    /// #257.8: Home's Multiplayer button, nearby notice and sheet.
    @StateObject private var togetherEntry: TogetherEntry
    /// Shows Multiplayer on Home while the server switch is on.
    @ObservedObject private var appConfig: AppConfigStore
    /// #232: a friend's quiz link waiting to start.
    @ObservedObject private var sharedQuiz: SharedQuizInbox
    /// #253: the start setup before Home.
    @ObservedObject private var startSetup: StartSetupGate
    /// #253: "Multiplayer" in the setup opens the Multiplayer sheet once Home is back.
    @State private var opensTogetherSheet = false

    init(appState: AppState) {
        let quizViewModel = appState.sharedQuizViewModel()
        _viewModel = StateObject(wrappedValue: quizViewModel)
        _appConfig = ObservedObject(wrappedValue: appState.appConfig)
        _sharedQuiz = ObservedObject(wrappedValue: appState.sharedQuizInbox)
        _startSetup = ObservedObject(wrappedValue: appState.startSetup)
        _togetherEntry = StateObject(wrappedValue: TogetherEntry { appState.makeRoomViewModel(for: quizViewModel) })
        _dailyChallenge = StateObject(wrappedValue: DailyChallengeViewModel(network: appState.networkService))
        var signInPromptAtLaunch: SignInPromptPurchase?
        #if DEBUG
            // `--ui-test-signin-prompt`: present the #58 §9 contextual sign-in
            // sheet directly — it is otherwise reachable only through a real
            // StoreKit purchase, which the sim can't perform.
            if CommandLine.arguments.contains("--ui-test-signin-prompt") { signInPromptAtLaunch = .plus }
        #endif
        _signInPrompt = StateObject(wrappedValue: SignInPromptCoordinator(
            persistenceStore: appState.persistenceStore,
            analytics: appState.analytics,
            presented: signInPromptAtLaunch
        ))
    }

    var body: some View {
        Group {
            // #253 (founder 2026-12-02): the first launch's setup is the
            // onboarding; the microphone is asked for when it is needed.
            if startSetup.isPresented {
                startSetupScreen
            } else {
                mainContent
            }
        }
        .animation(reduceMotion ? nil : .easeInOut, value: startSetup.isPresented)
        // #255: the thank-you after a question report, over whatever screen is up.
        .overlay(alignment: .top) {
            QuestionReportNoticeHost(outbox: appState.questionReportOutbox)
        }
        .onChange(of: scenePhase, initial: true) { _, phase in windowPhaseChanged(phase) }
        // #232: a friend's link opens over the first launch's setup once the
        // AI disclosure on its first question was accepted (#240 audit finding 23).
        .onReceive(sharedQuiz.$token) { token in
            // @Published delivers before the new value is stored.
            if token != nil { Task { openPendingSharedQuiz() } }
        }
        .onChange(of: appConfig.sharedQuizEnabled) { _, _ in openPendingSharedQuiz() }
        // #232: the first launch asks iOS (no paste alert) whether a link waits.
        .task(id: appConfig.sharedQuizEnabled) {
            guard appConfig.sharedQuizEnabled else { return }
            await sharedQuiz.checkClipboard()
        }
    }

    // MARK: - Start setup (#253)

    private var startSetupScreen: some View {
        let options = viewModel.startSetupWhoOptions(multiplayerEnabled: appConfig.multiplayerEnabled)
        return StartSetupView(
            whoOptions: options,
            flow: startSetup.isFirstLaunch ? StartSetupFlow() : StartSetupFlow(preselected: startSetupPreselection),
            isFirstLaunch: startSetup.isFirstLaunch,
            asksMicrophone: startSetup.asksMicrophone,
            actions: StartSetupView.Actions(
                skip: skipStartSetup,
                finish: finishStartSetup,
                stepViewed: startSetup.stepViewed,
                disclosureAccepted: startSetupDisclosureAccepted,
                requestMicrophone: startSetup.requestMicrophone
            )
        )
        .alert("Don't show this again?", isPresented: neverAgainBinding) {
            Button("Yes") { answerNeverAgain(true) }
                .accessibilityIdentifier("setup.neverAgain.yes")
            Button("Not now", role: .cancel) { answerNeverAgain(false) }
                .accessibilityIdentifier("setup.neverAgain.notNow")
        } message: {
            Text("You can change how you play anytime under How you play.")
        }
        // Home is not on screen yet, so the setup asks for the family topics
        // itself: "With kids" is offered only while there are some.
        .task(id: startSetupFamilyRequest) {
            await viewModel.refreshFamilyTopics(enabled: startSetupFamilyRequest.enabled, language: startSetupFamilyRequest.language)
        }
    }

    private struct FamilyTopicsRequest: Equatable {
        let enabled: Bool
        let language: String
    }

    private var startSetupFamilyRequest: FamilyTopicsRequest {
        FamilyTopicsRequest(enabled: appConfig.familyModeEnabled, language: Language.selectable(viewModel.settings.language).id)
    }

    /// What decides whether the setup may come up now.
    private var startSetupContext: StartSetupGate.Context {
        StartSetupGate.Context(
            opensLink: sharedQuiz.token != nil || appState.roomInvites.invite != nil,
            isCarPlayActive: viewModel.isCarPlaySceneForeground,
            isAtRest: isAtRestForSignInPrompt(quizState: viewModel.quizState) && viewModel.quizScreen == .home
        )
    }

    private func windowPhaseChanged(_ phase: ScenePhase) {
        switch phase {
        case .active:
            startSetup.windowBecameActive(startSetupContext)
            // #255: reports a previous run or a dead network left on the phone.
            appState.questionReportOutbox.flush()
        case .background: startSetup.windowEnteredBackground()
        default: break
        }
    }

    /// The setup comes before Home: it ends on Home (or the Multiplayer sheet), never on
    /// a screen left open before the break.
    private func finishStartSetup(_ picks: StartSetupFlow.Picks) {
        let preselected = startSetup.isFirstLaunch ? nil : startSetupPreselection
        navModel.clearAll()
        viewModel.applyStartSetup(picks)
        opensTogetherSheet = picks.who == .multiplayer
        startSetup.complete(picks, preselected: preselected)
    }

    /// How the app plays now, before the setup's answers are applied.
    private var startSetupPreselection: StartSetupFlow.Picks {
        viewModel.startSetupPreselection(
            lastWho: startSetup.lastWho,
            options: viewModel.startSetupWhoOptions(multiplayerEnabled: appConfig.multiplayerEnabled)
        )
    }

    /// The disclosure is accepted: a friend's link that waited for it opens.
    private func startSetupDisclosureAccepted() {
        startSetup.disclosureAccepted()
        openPendingSharedQuiz()
    }

    private var neverAgainBinding: Binding<Bool> {
        Binding(get: { startSetup.asksNeverAgain }, set: { _ in })
    }

    /// "Don't show this again?" answered: either way the setup closes on Home.
    private func answerNeverAgain(_ neverAgain: Bool) {
        startSetup.answerNeverAgain(neverAgain)
    }

    /// "Skip" lands where finishing lands, on Home, with the settings as
    /// they were.
    private func skipStartSetup(on step: StartSetupFlow.Step) {
        navModel.clearAll()
        opensTogetherSheet = false
        startSetup.skip(on: step)
    }

    /// "Replay intro" in Settings: the intro is the start setup since #253;
    /// like every setup it ends on Home.
    private func replayOnboarding() {
        startSetup.showAgain()
    }

    /// Start a quiz that plays the delivered custom pack (#95). Moved here
    /// from SettingsView (#111): MyPacks is now built inside this
    /// view's single route-destination closure below, and the
    /// teardown that used to require a broadcast notification is now
    /// automatic — flipping `quizState` to `.startingQuiz` clears the pushed
    /// stack via `navModel.handleQuizStateChange` (the single `.onReceive`
    /// teardown below), so this closure needs no notification post of its own.
    private func playPack(_ pack: PackPlay) {
        viewModel.beginQuizStart(pack: pack)
    }

    /// #155: the TestFlight-only rating affordance for the question + result
    /// screens. Gating lives inside the entry (`BuildChannel`), so an App Store
    /// build builds this and renders nothing.
    /// PRE-APP-STORE REMOVAL: delete this and its two call sites (see TODO.md).
    private var ratingEntry: QuestionRatingEntry {
        var entry = appState.makeQuestionRatingEntry(for: viewModel)
        entry.openFeedback = { presentFeedback() }
        return entry
    }

    private func roomFlow(_ room: RoomViewModel) -> some View {
        RoomFlowView(
            viewModel: room,
            packs: appState.myPacksViewModel,
            createPack: MyPacksCreatePack(
                orderViewModel: appState.orderPackViewModel,
                appConfig: appState.appConfig,
                defaultLanguage: viewModel.settings.language
            ),
            reportEntry: appState.makeQuestionReportEntry(for: room),
            reportOutbox: appState.questionReportOutbox,
            onShowPlans: {
                self.room = nil
                viewModel.showPaywall = true
            },
            onClose: { self.room = nil }
        )
    }

    /// #255: "Report question" in the ⋯ menu, every build.
    private var reportEntry: QuestionReportEntry {
        appState.makeQuestionReportEntry(for: viewModel)
    }

    /// #109: capture the CURRENT screen, then present the feedback sheet.
    /// Capture must happen before presentation so the shot shows the reported
    /// screen, not the sheet. Ignored while one is open. (Replaces the former
    /// shake gesture, which misfired constantly in a moving car.)
    private func presentFeedback() {
        guard feedbackPresentation == nil else { return }
        feedbackPresentation = appState.makeFeedbackPresentation(for: viewModel)
    }

    /// Open the create-pack sheet from Home (Settings does the same). The view
    /// model lives on AppState (#146); `prepareForPresentation` decides whether
    /// this is a fresh form or the still-running order from last time.
    private func presentOrderFlow() {
        appState.orderPackViewModel.prepareForPresentation(defaultLanguage: viewModel.settings.language)
        navModel.orderFlowPresented = true
    }

    /// The gear on Home pushes Settings onto the Play tab's stack.
    private func openSettingsFromHome() {
        viewModel.settingsOpenedFromHome()
        navModel.path.append(.settings)
    }

    private func openRoom(invite: RoomInvite?) {
        guard room == nil else { return }
        let game = appState.makeRoomViewModel(for: viewModel)
        // A join link over the Multiplayer sheet: the sheet goes first.
        presentGame(game)
        if let invite { Task { await game.join(invite) } }
    }

    /// #257.8: the player hosted or joined in the Multiplayer sheet (or a link
    /// opened a game); the game takes the full screen once the sheet is gone.
    private func presentGame(_ game: RoomViewModel) {
        guard room == nil else { return }
        room = togetherEntry.gameOpened(game)
    }

    private var homeTogether: TogetherEntry? {
        appConfig.multiplayerEnabled ? togetherEntry : nil
    }

    /// #253: "Multiplayer" in the start setup opens the sheet once Home is back.
    private func openTogetherAfterSetup() {
        guard opensTogetherSheet else { return }
        opensTogetherSheet = false
        togetherEntry.syncSearch(offered: togetherSync.offered, homeShowing: false)
        togetherEntry.openSheet(source: .button)
    }

    private func togetherSheetDismissed() {
        if let game = togetherEntry.sheetDismissed(), room == nil { room = game }
    }

    private func roomClosed() {
        offerPendingSignInPrompt()
    }

    /// What decides whether Home searches for games nearby (and shows Multiplayer).
    struct TogetherSync: Equatable {
        let offered: Bool
        let homeShowing: Bool
        let sheetUp: Bool
        let hasRoom: Bool
    }

    private var togetherSync: TogetherSync {
        TogetherSync(
            offered: TogetherEntry.isOffered(enabled: appConfig.multiplayerEnabled, kidsOn: viewModel.isFamilyModeOn),
            homeShowing: viewModel.quizScreen == .home && viewModel.quizState == .idle && navModel.isHomeOnTop
                && room == nil && !startSetup.isPresented,
            sheetUp: togetherEntry.isSheetUp,
            hasRoom: togetherEntry.room != nil
        )
    }

    /// #217.4: the sign-in prompt never covers another screen; it shows once
    /// no paywall, order flow, game together or quiz is up. `quizState` is
    /// passed by the state observer, which runs before the new value is stored.
    private func isAtRestForSignInPrompt(quizState: QuizState) -> Bool {
        !viewModel.showPaywall && !navModel.orderFlowPresented && room == nil && quizState == .idle
    }

    private func signInPromptPurchaseCompleted(_ purchase: SignInPromptPurchase) {
        signInPrompt.purchaseCompleted(purchase, canPresentNow: isAtRestForSignInPrompt(quizState: viewModel.quizState))
    }

    private func offerPendingSignInPrompt(quizState: QuizState? = nil) {
        guard isAtRestForSignInPrompt(quizState: quizState ?? viewModel.quizState) else { return }
        signInPrompt.presentPendingIfAny()
    }

    /// #217.4: the order sheet closed. A custom pack the server accepted (so
    /// it already sits on this phone's identity, and a sign-in moves it to
    /// the account) is offered for saving now, or after the quiz the sheet
    /// may have just started.
    private func orderFlowDismissed() {
        if let purchase = appState.orderPackViewModel.takeAcceptedPaidOrder() {
            signInPrompt.purchaseCompleted(purchase, canPresentNow: false)
        }
        offerPendingSignInPrompt()
    }

    private func signInPromptFinished(_ outcome: SignInPromptOutcome) {
        signInPrompt.finish(outcome)
        if outcome == .signedIn {
            Task { await appState.reloadAfterSignIn() }
        }
    }

    private func openPendingInvite() {
        // #217: Together is hidden in the App Store build: keep the link
        // unopened. The config is still the permissive default on a cold
        // launch, so it opens once the fetch turns the switch on.
        if appConfig.multiplayerHiddenByChannel { return }
        guard room == nil, viewModel.quizScreen == .home, let invite = appState.roomInvites.take() else { return }
        startSetup.linkOpened()
        openRoom(invite: invite)
    }

    /// #232: a friend's link starts its quiz at once; the mic is asked for at
    /// the start, as for every quiz. Waits while the switch is off (the config
    /// may still be the launch default), a game together is up or a quiz runs,
    /// and on a first launch until the onboarding's AI disclosure was accepted:
    /// spoken answers go to AI services, which App Review requires to be
    /// disclosed before first use (#209, #240 audit finding 23).
    private func openPendingSharedQuiz() {
        guard appConfig.sharedQuizEnabled, room == nil, viewModel.quizState == .idle,
              SharedQuizInbox.mayOpen(isOnboardingShown: startSetup.isFirstLaunch && startSetup.isPresented),
              let token = sharedQuiz.take() else { return }
        startSetup.linkOpened()
        viewModel.beginSharedQuiz(token: token)
    }

    /// The pushed screens, the same on both tabs' stacks.
    @ViewBuilder
    private func routeDestination(_ route: AppRoute) -> some View {
        switch route {
        case .settings:
            SettingsView(viewModel: viewModel, onReplayOnboarding: replayOnboarding)
        case .myPacks:
            MyPacksView(
                viewModel: appState.myPacksViewModel,
                onPlayPack: playPack,
                createPack: MyPacksCreatePack(
                    orderViewModel: appState.orderPackViewModel,
                    appConfig: appState.appConfig,
                    defaultLanguage: viewModel.settings.language
                )
            )
        case .allStats:
            ProfileStatsView(viewModel: appState.profileViewModel)
        #if DEBUG
            case .debugLog:
                DebugLogView()
            case .voiceButtonGallery:
                LivingVoiceButtonGallery()
        #endif
        }
    }

    private var tabs: some View {
        // #213.4 (founder 2026-10-28, bar B): Play and Profile. #257.8 (founder
        // 2026-12-08): the game together opens from Home, so no tab of its own.
        // The quiz runs on Play and hides the tab bar, so it keeps the full screen.
        TabView(selection: $navModel.selectedTab) {
            Tab("Play", systemImage: "play.circle", value: AppTab.play) {
                NavigationStack(path: $navModel.path) {
                    Group {
                        switch viewModel.quizScreen {
                        case .home:
                            HomeView(
                                viewModel: viewModel,
                                myPacks: appState.myPacksViewModel,
                                appConfig: appState.appConfig,
                                dailyChallenge: dailyChallenge,
                                sharedQuiz: sharedQuiz,
                                onCreatePack: presentOrderFlow,
                                together: homeTogether,
                                onOpenSettings: openSettingsFromHome
                            )
                        case .question:
                            QuestionView(viewModel: viewModel, ratingEntry: ratingEntry, reportEntry: reportEntry)
                        case .result:
                            ResultView(viewModel: viewModel, ratingEntry: ratingEntry, reportEntry: reportEntry)
                        case .setRecap:
                            SetRecapView(viewModel: viewModel)
                        case .completion:
                            CompletionView(viewModel: viewModel)
                        case .dailyEnd:
                            DailyRoundEndView(viewModel: viewModel)
                        case let .error(model):
                            ErrorView(viewModel: viewModel, model: model)
                        }
                    }
                    .animation(reduceMotion ? nil : .easeInOut, value: viewModel.quizState)
                    .toolbar(viewModel.quizScreen.showsTabBar ? .visible : .hidden, for: .tabBar)
                    // #111: single route table for the root stack's push chain —
                    // replaces the 4 imperative NavigationLink destinations.
                    .navigationDestination(for: AppRoute.self, destination: routeDestination)
                }
            }
            .accessibilityIdentifier("tab.play")

            Tab("Profile", systemImage: "person.crop.circle", value: AppTab.profile) {
                NavigationStack(path: $navModel.profilePath) {
                    ProfileView(viewModel: appState.profileViewModel, isPlus: viewModel.usageInfo?.isPlus) {
                        PlanSection(viewModel: viewModel)
                    }
                    .navigationDestination(for: AppRoute.self, destination: routeDestination)
                }
            }
            .accessibilityIdentifier("tab.profile")
        }
        // #216 (founder 2026-10-30) had the bar shrink to the Play button on scroll;
        // #224 (founder 2026-11-02): it stays full. iOS has no "shrink a bit" mode.
        .tabBarMinimizeBehavior(.never)
        .onChange(of: navModel.selectedTab) { _, tab in
            if tab == .profile { appState.profileViewModel.tabOpened() }
        }
    }

    @ViewBuilder
    private var mainContent: some View {
        tabs
        // #108C: keep the screen awake for the duration of an active quiz —
        // state and (#185 finding 7) recap narration all
        // affect the answer, and the flag must never outlive this view
        // (onDisappear force-resets it).
        .onAppear {
            screenAwakeWriter.apply(state: viewModel.quizState, isNarratingRecap: viewModel.isNarratingRecap)
            openTogetherAfterSetup()
        }
        .onDisappear {
            screenAwakeWriter.reset()
        }
        .onChange(of: viewModel.quizState) { _, newState in
            screenAwakeWriter.apply(state: newState, isNarratingRecap: viewModel.isNarratingRecap)
        }
        // #185 finding 7: recap narration starts/stops without a quizState
        // change (state stays `.finished` throughout) — re-evaluate so the
        // screen wakes for the narration and sleeps once it stops.
        .onChange(of: viewModel.isNarratingRecap) { _, isNarratingRecap in
            screenAwakeWriter.apply(state: viewModel.quizState, isNarratingRecap: isNarratingRecap)
        }
        // #253: the app's explanation before iOS asks for the microphone at
        // a quiz start; a swipe away counts as read, iOS asks next.
        .sheet(isPresented: $viewModel.showsMicrophoneExplanation, onDismiss: viewModel.acknowledgeMicrophoneExplanation) {
            MicrophoneExplanationSheet(onAllow: viewModel.acknowledgeMicrophoneExplanation)
        }
        .sheet(isPresented: $viewModel.showPaywall, onDismiss: { offerPendingSignInPrompt() }) {
            PaywallView(
                storeManager: appState.storeManager,
                limitError: viewModel.quotaLimitError,
                plusMonthlyQuestions: appState.appConfig.plusMonthlyQuestions,
                voiceOnly: viewModel.usesVoiceOnlyLimit,
                onDismiss: { viewModel.showPaywall = false },
                onProductsMissing: viewModel.trackPaywallProductsMissing
            )
        }
        // #138 create-pack sheet, opened from Home or Settings. Presented here at
        // the root (not inside a pushed screen) so both entries share one
        // presentation; quiz-start teardown clears the flag via `navModel`.
        .sheet(isPresented: $navModel.orderFlowPresented, onDismiss: orderFlowDismissed) {
            OrderPackFlowView(
                viewModel: appState.orderPackViewModel,
                voice: appState.makeFeedbackVoice(for: viewModel),
                networkService: appState.networkService,
                // A pack just delivered: its size is unknown here and nothing of
                // it was played, so the start never asks to start over.
                onPlayPack: { playPack(PackPlay(packId: $0, questionCount: nil)) },
                onClose: { navModel.orderFlowPresented = false }
            )
        }
        .sheet(item: $signInPrompt.presented, onDismiss: signInPrompt.sheetDismissed) { purchase in
            ContextualSignInSheet(
                purchase: purchase,
                authService: appState.authService,
                onFinish: signInPromptFinished
            )
            .presentationDragIndicator(.visible)
        }
        // `.onReceive` subscribes to the publisher directly — the old
        // `.onChange(of: appState.storeManager.isPurchased)` never fired
        // because ContentView doesn't observe StoreManager (AppState has no
        // @Published members), so value-diffing had nothing to re-evaluate
        // against (#96 P1). Post-purchase side effects (entitlement sync,
        // usage refresh, paywall dismissal) live on the purchase outcome in
        // StoreManager/PaywallView now; this bridge only offers the #58
        // contextual sign-in prompt when Premium turns on.
        .onReceive(appState.storeManager.$isPurchased.removeDuplicates()) { isPurchased in
            guard isPurchased else { return }
            signInPromptPurchaseCompleted(.plus)
        }
        // #217.4: question credit never flips `isPurchased`; its purchase
        // outcome is the signal.
        .onReceive(appState.storeManager.$purchaseState.removeDuplicates()) { state in
            guard let purchase = SignInPromptPurchase.credit(after: state, voiceOnly: viewModel.usesVoiceOnlyLimit) else { return }
            signInPromptPurchaseCompleted(purchase)
        }
        // #111: the sole teardown path — entering `.startingQuiz` (from
        // `.idle`, or `.error` once #110's retry transition lands) clears the
        // pushed nav stack + the OrderProgress `isPresented` child in one
        // step, structurally covering every `startNewQuiz` call site
        // (voice "start", error-retry, and the button paths alike).
        // `.onReceive` (not `.onChange`) for the same reason as the
        // `isPurchased` bridge above: with mocked services `startNewQuiz`
        // can race `.idle → .startingQuiz → .askingQuestion` inside a single
        // SwiftUI render pass, and `.onChange` only diffs old/new value
        // *across* render passes — it silently skips the transient
        // `.startingQuiz` value and the teardown never runs. `.onReceive`
        // subscribes to the `@Published` pipeline directly, so every
        // intermediate value is delivered regardless of render coalescing
        // (found via RS-pack-nav-start, #111 T4).
        .onReceive(viewModel.$quizState) { newState in
            navModel.handleQuizStateChange(newState)
            offerPendingSignInPrompt(quizState: newState)
            // #232: the paste row is for before the first quiz only.
            if newState == .startingQuiz { sharedQuiz.quizStarted() }
        }
        .sheet(item: $feedbackPresentation) { presentation in
            FeedbackView(viewModel: presentation.viewModel)
        }
        .fullScreenCover(item: $room, onDismiss: roomClosed, content: roomFlow)
        .modifier(TogetherSheetModifier(
            entry: togetherEntry,
            sync: togetherSync,
            presentGame: presentGame,
            sheetDismissed: togetherSheetDismissed
        ))
        // #212: a join link opens the game once Home is on screen (never over
        // a solo quiz in progress).
        .onReceive(appState.roomInvites.$invite) { invite in
            // @Published delivers before the new value is stored: take it on
            // the next main-actor turn.
            if invite != nil { Task { openPendingInvite() } }
        }
        .onChange(of: viewModel.quizScreen) { _, _ in
            openPendingInvite()
            openPendingSharedQuiz()
        }
        // #232: the comparison of the sender's own link or an already played one.
        .sheet(item: $viewModel.sharedQuizComparison) { play in
            SharedQuizResultsSheet(network: viewModel.networkService, token: play.token)
        }
        // #232: a link that cannot be played (gone, nothing playable).
        .alert(
            viewModel.sharedQuizNotice ?? "",
            isPresented: Binding(
                get: { viewModel.sharedQuizNotice != nil },
                set: { if !$0 { viewModel.dismissSharedQuizNotice() } }
            )
        ) {
            Button("OK", role: .cancel) { viewModel.dismissSharedQuizNotice() }
        }
        // #242: a free extra category that is gone or played through.
        .alert(
            viewModel.extraCategoryNotice ?? "",
            isPresented: Binding(
                get: { viewModel.extraCategoryNotice != nil },
                set: { if !$0 { viewModel.dismissExtraCategoryNotice() } }
            )
        ) {
            Button("OK", role: .cancel) { viewModel.dismissExtraCategoryNotice() }
        }
        // #256: once a month, before Plus voice answers spend Voice pack credits.
        .alert(
            Text("You've used all \(viewModel.plusMonthlyVoiceLimit) Trubbo Plus voice answers this month."),
            isPresented: Binding(
                get: { viewModel.showsPlusVoiceWarning },
                set: { if !$0 { viewModel.dismissPlusVoiceWarning() } }
            )
        ) {
            Button("Keep using voice", role: .cancel) { viewModel.continueByVoiceAfterPlusWarning() }
            Button("Play without voice") { viewModel.playWithoutVoiceAfterPlusWarning() }
        } message: {
            Text("The next voice answers come from your Voice pack.")
        }
        .onChange(of: appConfig.multiplayerHiddenByChannel) { _, _ in openPendingInvite() }
        // #174: the corpus ran out mid-quiz and a 10-question set ended after 3.
        // Mounted here, on the root, because `startNewQuiz` has 9 call sites
        // (Home, voice "start", Play Again, error-retry…) and all of them must
        // surface the shortfall — the same structural argument as the `.onReceive`
        // nav teardown above.
        .alert(
            "Not enough questions",
            isPresented: Binding(
                get: { viewModel.questionShortfall != nil },
                set: { if !$0 { viewModel.dismissQuestionShortfall() } }
            ),
            presenting: viewModel.questionShortfall
        ) { shortfall in
            if shortfall.canStartShorter {
                Button("Start with \(shortfall.available) questions") {
                    viewModel.startWithAvailableQuestions(shortfall)
                }
            }
            // #180 track C: a reset frees corpus history, not the free quota.
            // #242: never for an extra category: it has no history to start over.
            if shortfall.reason == .corpus, !viewModel.settings.categories.contains(where: ExtraCategory.isExtra) {
                Button("Reset seen questions") {
                    viewModel.resetSeenQuestionsAndStart(shortfall)
                }
            }
            Button("Cancel", role: .cancel) { viewModel.dismissQuestionShortfall() }
        } message: { shortfall in
            if shortfall.reason == .quota, viewModel.usageInfo?.isPlus == true {
                Text("Only \(shortfall.available) Trubbo Plus questions left this month (you asked for \(shortfall.requested)).")
            } else if shortfall.reason == .quota {
                Text("Only \(shortfall.available) free questions left this month (you asked for \(shortfall.requested)).")
            } else {
                Text("Only \(shortfall.available) new questions left for you in \(shortfall.categoryName) (you asked for \(shortfall.requested)).")
            }
        }
        // #200: every start of a pack the phone has played through lands
        // here (Home, My packs, Play Again, spoken "znova"), like the shortfall.
        .alert(
            "Play this pack again from the start?",
            isPresented: Binding(
                get: { viewModel.packRestartOffer != nil },
                set: { if !$0 { viewModel.dismissPackRestartOffer() } }
            ),
            presenting: viewModel.packRestartOffer
        ) { pack in
            Button("Start over") { viewModel.restartPack(pack) }
            Button("Cancel", role: .cancel) { viewModel.dismissPackRestartOffer() }
        } message: { _ in
            Text("You've played every question in this pack.")
        }
        // #197: the one-time beta question about sending answer recordings.
        .modifier(AnswerRecordingConsentPrompt(isOnHome: viewModel.quizScreen == .home && navModel.isHomeOnTop))
        .environmentObject(navModel)
    }
}

#Preview {
    let appState = AppState()
    ContentView(appState: appState)
        .environmentObject(appState)
}
