//
//  SettingsView.swift
//  Hangs
//
//  Hangs redesign settings — bg-page background, grouped white cards,
//  pink/blue mono section labels. Matches Pencil NEW_Screen/Settings (Jjcs5).
//  #52 task 52.9.
//  #61 task 61.7: account section (Sign in with Apple / signed-in state / delete account).
//  #80: pinned HIG navigation bar — brand back chip leading, large-title collapse,
//  mono micro-caps pinned title, edge-swipe pop restored.
//

import AuthenticationServices
import AVFoundation
import Combine
import SwiftUI

struct SettingsView: View {
    @ObservedObject var viewModel: QuizViewModel
    /// AppState is always present in the environment (set in ContentView). SettingsView
    /// uses it to access `authService` for Sign in with Apple, sign-out, and account
    /// actions. Marked `optional` via `@EnvironmentObject` — nil only in raw Xcode previews
    /// that don't inject AppState; the real app and tests via NavigationStack always have it.
    @EnvironmentObject private var appState: AppState
    /// #138: the create-pack modal's presented-ness lives on the nav model so
    /// quiz-start teardown collapses it in the same step it empties the path.
    @EnvironmentObject private var navModel: NavigationModel
    @Environment(\.openURL) private var openURL

    // MARK: State

    @State private var showResetConfirmation = false
    /// The settings as they were when the screen opened (`setting_changed`).
    @State private var settingsOnOpen: QuizSettings?
    @State private var showDeleteConfirmation = false
    @StateObject private var account = AccountSettingsModel()

    // Custom packs (#95/#140): entry is open to all users; the admin-key field
    // is the Debug-only internal door.
    @State private var adminKeyInput: String = ""

    /// #184 voice-pipeline diagnostics (TestFlight/debug only).
    @StateObject private var diagnostics = VoiceDiagnosticsSettingsModel()

    // #138/#146: the order flow's view model is owned by AppState, not by this
    // view — closing "Preparing" must not cancel a paid order, and neither must
    // starting a quiz, which empties the pushed path this screen lives on.

    // #80: pinned-bar title fades in once the in-content hero scrolls away.
    @State private var isHeroCollapsed = false

    // #109: in-app feedback. Built when the row is tapped, with a screenshot of
    // the Settings screen + a snapshot of the quiz state; drives the sheet.
    @State private var feedbackPresentation: FeedbackPresentation?

    /// Collapse threshold for the large-title behavior (#80 Variant B): the
    /// pinned mono title appears only after the hero headline has scrolled
    /// under the bar (~hero title height + top padding).
    static func heroIsCollapsed(offsetY: CGFloat) -> Bool {
        offsetY > 96
    }

    // MARK: Body

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                // #194 C8 (canvas Bg-Settings): a plain large title, no accent rule.
                Text("SETTINGS")
                    .font(.hangsTitle)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .hangsHeadlineFit()
                    .accessibilityAddTraits(.isHeader)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, Theme.Hangs.Spacing.lg)
                    .padding(.top, Theme.Hangs.Spacing.xs)
                    .padding(.bottom, Theme.Hangs.Spacing.lg)

                VStack(spacing: Theme.Hangs.Spacing.lg) {
                    voiceGroup
                    languageGroup
                    sessionGroup
                    audioFeedbackGroup
                    accountGroup
                    subscriptionGroup
                    packsGroup
                    aboutGroup
                    feedbackGroup
                    if BuildChannel.debugSurfacesEnabled() {
                        voiceDiagnosticsGroup
                    }
                    #if DEBUG
                        developerGroup
                    #endif
                }
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .padding(.bottom, Theme.Hangs.Spacing.xxl)
            }
        }
        .onScrollGeometryChange(for: Bool.self) { geometry in
            Self.heroIsCollapsed(offsetY: geometry.contentOffset.y + geometry.contentInsets.top)
        } action: { _, collapsed in
            withAnimation(.easeInOut(duration: 0.15)) { isHeroCollapsed = collapsed }
        }
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        // Founder batch 2026-07-12 (replaces #80's brand chip + custom edge-pan):
        // the system back button and native swipe-to-pop stay untouched — custom
        // navigation gestures proved fragile across iOS versions.
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .principal) {
                Text("SETTINGS")
                    .font(.hangsMono(13, weight: .semibold))
                    .tracking(2)
                    .foregroundColor(Theme.Hangs.Colors.ink)
                    .opacity(isHeroCollapsed ? 1 : 0)
                    .accessibilityHidden(!isHeroCollapsed)
            }
        }
        .task {
            account.reloadTokens()
        }
        .onAppear { settingsOnOpen = viewModel.settings }
        .onDisappear {
            if let settingsOnOpen { viewModel.trackSettingsChanges(since: settingsOnOpen) }
            settingsOnOpen = nil
        }
        .onReceive(NotificationCenter.default.publisher(for: .authSignedInSessionDropped)) { _ in
            // A signed-in session was dropped out-of-band (refresh 401) — reload so the
            // account section reflects the fresh anon identity (I7).
            account.reloadTokens()
        }
        .alert("Reset Question History?", isPresented: $showResetConfirmation) {
            Button("Cancel", role: .cancel) {}
            Button("Reset", role: .destructive) { viewModel.resetQuestionHistory() }
        } message: {
            Text("This will allow you to see all questions again. This action cannot be undone.")
        }
        .alert("Delete account?", isPresented: $showDeleteConfirmation) {
            Button("Cancel", role: .cancel) {}
            Button("Delete", role: .destructive) {
                account.deleteAccount(auth: appState.authService, onIdentityChanged: appState.identityChanged)
            }
        } message: {
            Text("This permanently removes your data, history, and Trubbo Plus access. This can't be undone.")
        }
        .alert(
            "Something went wrong",
            isPresented: Binding(
                get: { account.errorMessage != nil },
                set: { if !$0 { account.errorMessage = nil } }
            ),
            presenting: account.errorMessage
        ) { _ in
            Button("OK", role: .cancel) { account.errorMessage = nil }
        } message: { message in
            Text(message)
        }
        .sheet(isPresented: $viewModel.showingMicrophonePicker) {
            AudioDevicePickerView(viewModel: viewModel)
        }
        .sheet(item: $feedbackPresentation) { presentation in
            FeedbackView(viewModel: presentation.viewModel)
        }
        // The order sheet itself is presented by ContentView, shared with Home.
    }

    /// Open the create-pack modal (#138). The view model lives on AppState
    /// (#146), so it is the same object across close/reopen AND across a quiz
    /// start; `prepareForPresentation` decides whether this is a fresh form or
    /// the still-running order from last time.
    private func presentCreatePack() {
        appState.orderPackViewModel.prepareForPresentation(defaultLanguage: viewModel.settings.language)
        navModel.orderFlowPresented = true
    }

    // MARK: - Groups

    private var voiceGroup: some View {
        groupSection(label: "voice") {
            // Master command toggle (#96 P2, pen `gEPhB`). Governs the whole
            // screen-scoped command listener; default ON. Refreshes the window
            // immediately so flipping it off tears the listener down at once.
            HangsToggleRow(
                label: "Voice commands",
                subtitle: "Control the quiz by voice, without tapping",
                isOn: $viewModel.settings.voiceCommandsEnabled
            )
            .accessibilityIdentifier("settings.voiceCommands")
            .onChange(of: viewModel.settings.voiceCommandsEnabled) { _, _ in
                viewModel.refreshCommandWindow()
            }

            hairline

            // #179 D1: the words are shown until the driver turns them off (the
            // #174 five-quiz expiry is gone — it hid them from the one person who
            // still needed them). The row reads the effective state.
            HangsToggleRow(
                label: "Command hints",
                subtitle: "Show the voice commands you can say",
                isOn: Binding(
                    get: { viewModel.showsVoiceHints },
                    set: { viewModel.settings.voiceHintsEnabled = $0 }
                )
            )
            .accessibilityIdentifier("settings.voiceHints")

            hairline

            HangsToggleRow(
                label: "Auto-confirm answers",
                subtitle: "Your answer is sent automatically after \(Config.autoConfirmDelaySecs) seconds unless you change it",
                isOn: $viewModel.settings.autoConfirmEnabled
            )
            .accessibilityIdentifier("settings.autoConfirm")

            hairline

            HangsConfigRow(
                label: "Microphone",
                value: viewModel.currentInputDeviceName
            ) {
                viewModel.showingMicrophonePicker = true
            }
            .accessibilityIdentifier("settings-microphone-row")

            hairline

            // #82 item 1 (decision 7, Variant B): re-expose the Call Mode
            // switch the mic-picker footnote points at — Bluetooth mics
            // (car, headset) need the call-mode audio session. The mode
            // model and switch logic existed but were reachable from no
            // screen, leaving the footnote a dangling pointer.
            HangsToggleRow(
                label: "Call Mode",
                // Same catalog key as AudioMode.callMode's description — one
                // translation serves both (founder batch 2026-07-12: the bare
                // toggle didn't explain what Call Mode does).
                subtitle: "Uses Bluetooth microphone (may show as phone call in car)",
                isOn: Binding(
                    get: { viewModel.selectedAudioMode.id == "call" },
                    set: { _ in viewModel.toggleAudioMode() }
                )
            )
            .accessibilityIdentifier("settings-call-mode-toggle")
        }
    }

    private var languageGroup: some View {
        groupSection(label: "language") {
            Menu {
                ForEach(Language.selectableLanguages) { language in
                    Button(language.nativeName) { viewModel.chooseLanguage(language.id) }
                        .accessibilityIdentifier("settings.language.\(language.id)")
                }
            } label: {
                // #240.3: the row look without a button of its own, so VoiceOver
                // reads the menu as one named control (was a nameless button).
                HangsConfigRowLabel(
                    // Founder 2026-10-30: one language for everything — the
                    // interface follows it too (`InterfaceLanguage`).
                    label: "Quiz language",
                    value: Language.selectable(viewModel.settings.language).nativeName,
                    subtitle: "Questions, voice and the whole app"
                )
            }
            .accessibilityIdentifier("settings-language-menu")
        }
    }

    // MARK: - Session group (#68, founder decision 6 Variant A)

    // Four menu rows exposing the driving-critical session fields that were
    // previously code-only. Design reference: Pencil NEW_Screen/Settings (Jjcs5).

    private var sessionGroup: some View {
        groupSection(label: "session") {
            sessionMenuRow(
                label: "Thinking time",
                subtitle: "Pause before the microphone turns on",
                idPrefix: "settings.thinkingTime",
                options: QuizSettings.thinkingTimeOptions,
                selection: $viewModel.settings.thinkingTime,
                display: Self.thinkingTimeDisplay,
                optionId: { $0 == QuizSettings.unlimitedThinkingTime ? "noLimit" : "\($0)" }
            )
            .accessibilityIdentifier("settings-thinking-time-menu")

            hairline

            sessionMenuRow(
                label: "Questions per session",
                idPrefix: "settings.questionCount",
                options: QuizSettings.questionCountOptions,
                selection: $viewModel.settings.numberOfQuestions,
                display: Self.questionCountDisplay
            )
            .accessibilityIdentifier("settings-question-count-menu")

            hairline

            sessionMenuRow(
                label: "Auto-advance delay",
                subtitle: "Pause on the result before the next question",
                idPrefix: "settings.autoAdvance",
                options: QuizSettings.autoAdvanceDelayOptions,
                selection: $viewModel.settings.autoAdvanceDelay,
                display: Self.autoAdvanceDisplay,
                optionId: { $0 == QuizSettings.waitForNextAutoAdvance ? "waitForNext" : "\($0)" }
            )
            .accessibilityIdentifier("settings-auto-advance-menu")

            hairline

            // #132 E (founder pick 2026-07-29): when answers are revealed —
            // per question (today's default) or all at once after the set.
            Menu {
                ForEach(AnswerRevealMode.allCases) { mode in
                    Button(mode.displayName) {
                        viewModel.settings.answerRevealMode = mode
                    }
                    .accessibilityIdentifier("settings.answerReveal.\(mode.rawValue)")
                }
            } label: {
                HangsConfigRowLabel(
                    label: "When to show answers",
                    value: viewModel.settings.answerRevealMode.displayName
                )
            }
            .accessibilityIdentifier("settings-answer-reveal-menu")
        }
    }

    private func sessionMenuRow(
        label: LocalizedStringKey,
        subtitle: LocalizedStringKey? = nil,
        idPrefix: String,
        options: [Int],
        selection: Binding<Int>,
        display: @escaping (Int) -> String,
        optionId: @escaping (Int) -> String = { "\($0)" }
    ) -> some View {
        // a11y-id: call-site — each caller names the menu (settings-*-menu)
        Menu {
            ForEach(options, id: \.self) { option in
                Button(display(option)) { selection.wrappedValue = option }
                    .accessibilityIdentifier("\(idPrefix).\(optionId(option))")
            }
        } label: {
            // #240.3: the row look without a button of its own, so VoiceOver
            // reads the menu as one named control (was a nameless button).
            HangsConfigRowLabel(
                label: label,
                value: display(selection.wrappedValue),
                subtitle: subtitle
            )
        }
    }

    /// "10s".
    private static func secondsDisplay(_ seconds: Int) -> String {
        String(localized: "\(seconds)s", bundle: .interface, locale: .interface, comment: "Seconds value in session settings, e.g. 10s")
    }

    /// #243.8: "10s", or "No limit".
    private static func thinkingTimeDisplay(_ seconds: Int) -> String {
        guard seconds == QuizSettings.unlimitedThinkingTime else { return secondsDisplay(seconds) }
        return String(localized: "No limit", bundle: .interface, locale: .interface, comment: "Thinking time setting: no countdown, the question waits for the spoken answer command or a tap")
    }

    /// #243.8: "8s", "Right after the verdict" or "Wait for "next"".
    private static func autoAdvanceDisplay(_ seconds: Int) -> String {
        switch seconds {
        case QuizSettings.rightAfterVerdictAutoAdvance:
            String(localized: "Right after the verdict", bundle: .interface, locale: .interface, comment: "Auto-advance setting: the next question follows a short moment after the spoken verdict")
        case QuizSettings.waitForNextAutoAdvance:
            String(localized: "Wait for \"next\"", bundle: .interface, locale: .interface, comment: "Auto-advance setting: the result stays until the player taps Next or says the next command")
        default:
            secondsDisplay(seconds)
        }
    }

    /// "10 questions" per the approved frame.
    private static func questionCountDisplay(_ count: Int) -> String {
        String(localized: "\(count) questions", bundle: .interface, locale: .interface, comment: "Questions-per-session value in session settings")
    }

    private var audioFeedbackGroup: some View {
        groupSection(label: "audio feedback") {
            HangsToggleRow(
                label: "Read aloud",
                subtitle: "Questions, results and scores",
                isOn: Binding(
                    get: { !viewModel.settings.isMuted },
                    set: { viewModel.settings.isMuted = !$0 }
                )
            )
            .accessibilityIdentifier("settings-speak-scores-toggle")

            hairline

            HangsToggleRow(
                label: "Recording sounds",
                subtitle: "A short tone when the microphone turns on. The vibration stays.",
                isOn: $viewModel.settings.recordingSoundsEnabled
            )
            .accessibilityIdentifier("settings-recording-sounds-toggle")
        }
    }

    // MARK: - Account group (#61 task 61.7)

    // Placed after audio-feedback, before about — founder decision 2026-06-29.
    // Design reference: Pencil NEW_Screen/Settings-SignedOut (taml6), Settings-SignedIn (JB9Oi),
    // Settings-DeleteConfirm (PmJ3A).

    @ViewBuilder
    private var accountGroup: some View {
        if let tokens = account.currentTokens, tokens.isSignedIn {
            signedInAccountGroup(tokens: tokens)
        } else {
            signedOutAccountGroup
        }
    }

    private var signedOutAccountGroup: some View {
        groupSection(label: "account") {
            VStack(spacing: 0) {
                // #194 C8: the gap belongs between the intro and the button only;
                // the rows below sit flush like every other group.
                VStack(spacing: Theme.Hangs.Spacing.sm) {
                    Text("Sign in to keep Trubbo Plus and your history when you reinstall.")
                        .font(.hangsBody)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
                        .multilineTextAlignment(.leading)
                        .frame(maxWidth: .infinity, alignment: .leading)

                    SignInWithAppleButton(.signIn) { request in
                        account.prepareSignInRequest(request, auth: appState.authService)
                    } onCompletion: { result in
                        account.handleSignInResult(result, auth: appState.authService)
                    }
                    .signInWithAppleButtonStyle(.black)
                    .frame(height: 50)
                    .clipShape(Capsule())
                    .disabled(account.isSigningIn)
                    .accessibilityIdentifier("account.signInWithApple")
                }
                .padding(Theme.Hangs.Spacing.md)

                hairline

                // Anonymous users have a server-side identity from first launch,
                // so GDPR/App Store data-deletion (5.1.1(v)) must be reachable
                // without signing in. Reuses the signed-in flows: DELETE /auth/me
                // re-bootstraps a fresh anon identity.
                HangsConfigRow(
                    label: "Export my data",
                    value: "",
                    valueColor: Theme.Hangs.Colors.muted,
                    showsChevron: true
                ) {
                    account.exportData(auth: appState.authService)
                }
                .accessibilityIdentifier("account.exportData")

                hairline

                HangsConfigRow(
                    label: "Delete my data",
                    value: "",
                    valueColor: Theme.Hangs.Colors.error
                ) {
                    showDeleteConfirmation = true
                }
                .accessibilityIdentifier("account.deleteMyData")
                .disabled(account.isDeletingAccount)
            }
        }
    }

    private func signedInAccountGroup(tokens _: AuthTokens) -> some View {
        groupSection(label: "account") {
            VStack(spacing: 0) {
                HangsValueRow(label: "Signed in with", value: "Apple")
                    .accessibilityIdentifier("account.provider")
                hairline
                HangsConfigRow(
                    label: "Export my data",
                    value: "",
                    valueColor: Theme.Hangs.Colors.muted,
                    showsChevron: true
                ) {
                    account.exportData(auth: appState.authService)
                }
                .accessibilityIdentifier("account.exportData")

                hairline

                HangsConfigRow(
                    label: "Sign out",
                    value: "",
                    valueColor: Theme.Hangs.Colors.error,
                    showsChevron: false,
                    labelColor: Theme.Hangs.Colors.error
                ) {
                    account.signOut(auth: appState.authService, onIdentityChanged: appState.identityChanged)
                }
                .accessibilityIdentifier("account.signOut")

                hairline

                HangsConfigRow(
                    label: "Delete account",
                    value: "",
                    valueColor: Theme.Hangs.Colors.error
                ) {
                    showDeleteConfirmation = true
                }
                .accessibilityIdentifier("account.deleteAccount")
                .disabled(account.isDeletingAccount)
            }
        }
    }

    // MARK: - Subscription group (#93 subscription IAP)

    // Proactive, discoverable paywall entry: shows the current plan state and
    // opens the existing paywall sheet (ContentView owns presentation via
    // viewModel.showPaywall). Restore purchase lives on the paywall itself,
    // so this row is also its discoverable home — no duplicated restore logic.
    // Reads viewModel.usageInfo (refreshed on Home appear); no extra network call.

    private var subscriptionGroup: some View {
        groupSection(label: "subscription") {
            HangsConfigRow(
                label: "Plan",
                value: subscriptionPlanDisplay,
                showsChevron: true
            ) {
                viewModel.presentPaywall(source: .settings)
            }
            .accessibilityIdentifier("settings.subscription")
        }
    }

    private var subscriptionPlanDisplay: String {
        guard let usage = viewModel.usageInfo else {
            // #123 Track A: previously the literal "Free" — briefly told a
            // subscriber they were on the free plan. Read as loading, not as
            // a (possibly wrong) answer.
            return String(localized: "Loading…", bundle: .interface, locale: .interface, comment: "Settings subscription row value before usage has loaded")
        }
        // #256: on the voice-only limit only voice answers are counted.
        if let allowance = usage.voiceOnlyAllowance {
            return usage.isPlus
                ? String(localized: "Trubbo Plus · \(allowance.remaining) voice answers", bundle: .interface, locale: .interface, comment: "Settings subscription row value on the voice-only limit: Trubbo Plus with voice answers left this month")
                : String(localized: "Free · \(allowance.remaining) voice answers", bundle: .interface, locale: .interface, comment: "Settings subscription row value on the voice-only limit: free plan with voice answers left this month (pack credits included)")
        }
        if usage.isPlus {
            guard let remaining = usage.remaining, let limit = usage.questionsLimit else {
                return "Trubbo Plus"
            }
            return String(localized: "Trubbo Plus · \(remaining) of \(limit) left", bundle: .interface, locale: .interface, comment: "Settings subscription row value: Trubbo Plus with remaining monthly questions")
        }
        if usage.creditBalance > 0 {
            return String(localized: "Free · \(usage.creditBalance) credits", bundle: .interface, locale: .interface, comment: "Settings subscription row value: free plan with pack credits remaining")
        }
        return String(localized: "Free · \(usage.remaining ?? 0) of \(usage.questionsLimit ?? 0) left", bundle: .interface, locale: .interface, comment: "Settings subscription row value: free plan with remaining monthly questions")
    }

    private var aboutGroup: some View {
        groupSection(label: "about") {
            HangsValueRow(label: "Version", value: appVersion)

            hairline

            // The played-question history no longer blocks play (#376); this row
            // is how a player brings played questions back.
            HangsConfigRow(
                label: "Reset question history",
                value: "\(viewModel.questionHistoryCount)",
                subtitle: "Played questions don't repeat. Resetting brings them back."
            ) {
                if viewModel.questionHistoryCount > 0 {
                    showResetConfirmation = true
                }
            }
            .accessibilityIdentifier("settings.resetHistory")

            hairline

            HangsConfigRow(
                label: "Privacy Policy",
                value: "",
                valueColor: Theme.Hangs.Colors.muted,
                showsChevron: true
            ) {
                openURL(Config.privacyPolicyURL)
            }
            .accessibilityIdentifier("settings.privacyPolicy")

            hairline

            HangsConfigRow(
                label: "Terms of Use",
                value: "",
                valueColor: Theme.Hangs.Colors.muted,
                showsChevron: true
            ) {
                openURL(Config.termsOfUseURL)
            }
            .accessibilityIdentifier("settings.termsOfUse")

            hairline

            NavigationLink(value: AppRoute.soundCredits) {
                HangsConfigRow(label: "Sound authors", value: "", valueColor: Theme.Hangs.Colors.muted, showsChevron: true, action: {})
                    .allowsHitTesting(false)
            }
            .accessibilityIdentifier("settings.soundCredits")

            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
                // EU AI Act Art. 50 transparency: users must be told they are
                // interacting with AI-generated content.
                Text("Questions are created and answers evaluated with the help of AI. Questions are checked against sources, but a mistake can still slip through now and then.")
                    .accessibilityIdentifier("settings.aiDisclosure")

                // #209 (guideline 5.1.2(i)): the onboarding AI services disclosure,
                // reachable again after onboarding. Keep the provider list in sync.
                Text("Your spoken answers and the topics you type for packs are processed by AI services from OpenAI, Anthropic, ElevenLabs, Amazon and OpenRouter.")
                    .accessibilityIdentifier("settings.aiServices")
            }
            .font(.hangsBody(12))
            .foregroundColor(Theme.Hangs.Colors.mutedFaint)
            .multilineTextAlignment(.leading)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 18)
            .padding(.vertical, Theme.Hangs.Spacing.sm)
        }
    }

    // MARK: - Feedback group (#109)

    // Manual entry point for the in-app beta feedback sheet — mirrors the
    // TestFlight/Debug-only feedback chip but is always discoverable. Captures a screenshot
    // of the Settings screen (still removable in the sheet) + the current quiz
    // state before presenting.

    private var feedbackGroup: some View {
        groupSection(label: "feedback") {
            HangsConfigRow(
                label: "Send feedback",
                value: "",
                valueColor: Theme.Hangs.Colors.muted,
                showsChevron: true
            ) {
                feedbackPresentation = appState.makeFeedbackPresentation(for: viewModel)
            }
            .accessibilityIdentifier("settings.sendFeedback")
        }
    }

    // MARK: - Custom packs group (#95, ungated #140)

    // Open to every user: the order flow itself is paid via StoreKit (#140).
    // The admin-key field — the internal no-charge testing door — compiles
    // only into Debug builds; a Release user build has no way to enter or
    // send an admin key. This lives OUTSIDE the paywall by design — custom
    // packs are a distinct concept from #93 credit packs.

    private var packsGroup: some View {
        groupSection(label: "custom packs") {
            VStack(spacing: 0) {
                #if DEBUG
                    HStack(spacing: 10) {
                        SecureField("Admin key", text: $adminKeyInput)
                            .font(.hangsBody(15))
                            .foregroundColor(Theme.Hangs.Colors.ink)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .accessibilityIdentifier("packs.adminKeyField")
                        Button("Save") {
                            let trimmed = adminKeyInput.trimmingCharacters(in: .whitespacesAndNewlines)
                            guard !trimmed.isEmpty else { return }
                            AdminKeyStore().save(trimmed)
                            adminKeyInput = ""
                        }
                        .font(.hangsBody(15, weight: .semibold))
                        .foregroundColor(Theme.Hangs.Colors.action)
                        .accessibilityIdentifier("packs.saveAdminKey")
                    }
                    .padding(.horizontal, 18)
                    .padding(.vertical, 14)

                    hairline
                #endif

                CreatePackRow(appConfig: appState.appConfig, action: presentCreatePack)
                    .accessibilityIdentifier("packs.createPack")

                hairline

                NavigationLink(value: AppRoute.myPacks) {
                    HangsConfigRow(label: "My packs", value: "", valueColor: Theme.Hangs.Colors.muted, showsChevron: true, action: {})
                        .allowsHitTesting(false)
                }
                .accessibilityIdentifier("packs.myPacks")
            }
        }
    }

    /// Tester-only readout of the voice-command recognizer state (#96 P2):
    /// master-toggle state, on-device asset availability, and the last command
    /// heard. Kept short for the row; the full failure reason goes to Sentry via
    /// `SilenceDetectionService.markCommandsUnavailable`.
    private var voiceCommandsDiagnostic: String {
        // #130: these are String-typed, so they need explicit localization —
        // bare literals here stayed English in a Slovak interface.
        if !viewModel.settings.voiceCommandsEnabled {
            return String(localized: "Off", bundle: .interface, locale: .interface, comment: "Voice-command status: the feature is switched off")
        }
        // Read the view-model's observable mirror (not the service's plain
        // property) so this row live-updates when the recognizer flips to
        // `.ready` after the model finishes installing (#96 S2).
        let base: String
        switch viewModel.commandAvailability {
        case .unknown: base = String(localized: "Checking…", bundle: .interface, locale: .interface, comment: "Voice-command status: availability is being determined")
        case .permissionNeeded: base = String(localized: "Not turned on", bundle: .interface, locale: .interface, comment: "Voice-command status: speech recognition was never allowed; the player can turn commands on from the quiz listen bar")
        case .permissionDenied: base = String(localized: "No permission", bundle: .interface, locale: .interface, comment: "Voice-command status: speech recognition is denied in iOS Settings")
        case .installingAssets: base = String(localized: "Installing…", bundle: .interface, locale: .interface, comment: "Voice-command status: on-device recognizer assets are downloading")
        case .ready: base = String(localized: "Ready", bundle: .interface, locale: .interface, comment: "Voice-command status: recognizer is ready")
        case .unavailable: base = String(localized: "Unavailable", bundle: .interface, locale: .interface, comment: "Voice-command status: recognizer could not start")
        }
        if let last = viewModel.lastRecognizedCommand {
            let word = VoiceCommandLexicon.spokenWord(last, language: viewModel.commandLanguage)
            return String(
                localized: "\(base) · heard \"\(word)\"",
                bundle: .interface, locale: .interface,
                comment: "Voice-command status with the last recognized command word appended"
            )
        }
        return base
    }

    // MARK: - Voice pipeline diagnostics (#184, TestFlight/debug only)

    /// The founder's in-car A/B switches for the answer pipeline plus the car
    /// sample collector. Product-neutral (App Store builds never see it): the
    /// defaults ARE the shipped behaviour; these only let one drive compare
    /// combinations without a rebuild. Saved recordings upload to the backend
    /// for the replay tests (#197); unsent ones can still be exported here.
    private var voiceDiagnosticsGroup: some View {
        groupSection(label: "voice diagnostics") {
            // Recognizer diagnostics (#96 P2): asset state + the last command
            // heard, so the founder can confirm on-device that recognition is
            // armed and firing. Full failure reason → Sentry. Tester-only since
            // #243.2 (founder, TF 2026-11-22: players read it as noise).
            HangsValueRow(label: "Speech recognition", value: voiceCommandsDiagnostic)
                .accessibilityIdentifier("settings-voice-commands-status")

            hairline

            HangsToggleRow(
                label: "Mic voice processing",
                subtitle: "Apple echo cancellation, noise suppression and gain control on the microphone, while sound plays from the iPhone or in Call Mode",
                isOn: Binding(
                    get: { diagnostics.voiceProcessingEnabled },
                    set: diagnostics.setVoiceProcessingEnabled
                )
            )
            .accessibilityIdentifier("settings-voice-processing-toggle")

            hairline

            // #185 track C: the #184 behaviour, only for an in-car comparison.
            HangsToggleRow(
                label: "Voice processing on car audio",
                subtitle: "Also on Bluetooth, CarPlay, AirPlay or wired output. iOS then moves the sound to the iPhone speaker",
                isOn: Binding(
                    get: { diagnostics.voiceProcessingOnExternalOutput },
                    set: diagnostics.setVoiceProcessingOnExternalOutput
                )
            )
            .disabled(!diagnostics.voiceProcessingEnabled)
            .accessibilityIdentifier("settings.voiceProcessingExternalOutputToggle")

            hairline

            // #208.7: the command listener stays up through the question read.
            HangsToggleRow(
                label: "Commands while the question is read",
                subtitle: "\"Repeat\" and \"next\" work while the question is read, on the iPhone speaker or a hands-free call route. The question then plays at call volume",
                isOn: Binding(
                    get: { diagnostics.commandsDuringReading },
                    set: diagnostics.setCommandsDuringReading
                )
            )
            .accessibilityIdentifier("settings.commandsDuringReadingToggle")

            hairline

            // #263.8: raw mic under the app's own voice, for the offline test
            // of commands said while the app reads. Records only, never acts.
            HangsToggleRow(
                label: "Record during read-out",
                subtitle: "Records the microphone while the app reads aloud over Bluetooth, CarPlay, AirPlay or wired audio, and sends it to the developer to test voice commands during reading",
                isOn: Binding(
                    get: { diagnostics.recordDuringReadout },
                    set: diagnostics.setRecordDuringReadout
                )
            )
            .accessibilityIdentifier("settings.recordDuringReadoutToggle")

            hairline

            // #204.9: the app A/B tests the three switches below it marks
            // inactive (echo cancellation, front mic, neural detection).
            HangsToggleRow(
                label: "Automatic testing",
                subtitle: "The app sets echo cancellation, the front microphone and neural speech detection for each quiz and measures which works better. When off, you set them yourself",
                isOn: Binding(
                    get: { diagnostics.autoTesting },
                    set: diagnostics.setAutoTesting
                )
            )
            .accessibilityIdentifier("settings.autoTestingToggle")

            hairline

            // #204.4: echo cancellation without voice processing, car routes only.
            HangsToggleRow(
                label: "Echo cancellation on car audio",
                subtitle: "Removes the quiz's own sound from the microphone on Bluetooth, CarPlay or wired output, without moving the sound. iPhone models from 2024 on",
                isOn: Binding(
                    get: { diagnostics.echoCancelledInputOnExternalRoutes },
                    set: diagnostics.setEchoCancelledInputOnExternalRoutes
                )
            )
            .disabled(diagnostics.autoTesting)
            .accessibilityIdentifier("settings.echoCancelledInputToggle")

            hairline

            // #204.5: the front built-in mic, directional.
            HangsToggleRow(
                label: "Front microphone, directional",
                subtitle: "Records with the iPhone's front microphone in a cardioid pattern when the iPhone's own microphone is used without voice processing",
                isOn: Binding(
                    get: { diagnostics.frontCardioidMic },
                    set: diagnostics.setFrontCardioidMic
                )
            )
            .disabled(diagnostics.autoTesting)
            .accessibilityIdentifier("settings.frontCardioidMicToggle")

            hairline

            audioRouteRow

            hairline

            // #185 track C: the software stand-in for voice processing in the
            // car, on the upload only; the offline comparison decides it.
            HangsToggleRow(
                label: "Clean up uploaded answers",
                subtitle: "High-pass filter and level normalization on the audio sent for transcription. Saved recordings stay unprocessed",
                isOn: Binding(
                    get: { diagnostics.conditionAnswerUpload },
                    set: diagnostics.setConditionAnswerUpload
                )
            )
            .accessibilityIdentifier("settings.conditionAnswerUploadToggle")

            hairline

            // #204 track 204.3: A/B of the end-of-answer detector in the car.
            HangsToggleRow(
                label: "Neural speech detection",
                subtitle: "An on-device speech model decides when you finished answering, instead of the sound level",
                isOn: Binding(
                    get: { diagnostics.neuralVADEnabled },
                    set: diagnostics.setNeuralVADEnabled
                )
            )
            .disabled(diagnostics.autoTesting)
            .accessibilityIdentifier("settings.neuralVADToggle")

            hairline

            // #204.2: a re-record must not bring back the rejected transcript.
            HangsToggleRow(
                label: "Avoid rejected transcript",
                subtitle: "When you record an answer again, transcription looks for a different result than the one you rejected",
                isOn: Binding(
                    get: { diagnostics.avoidRejectedTranscriptOnRetry },
                    set: diagnostics.setAvoidRejectedTranscriptOnRetry
                )
            )
            .accessibilityIdentifier("settings.avoidRejectedTranscriptToggle")

            hairline

            HangsToggleRow(
                label: "Send answer recordings",
                subtitle: "Sends your spoken answers to the developer to improve speech recognition",
                isOn: Binding(
                    get: { diagnostics.saveAnswerRecordings },
                    set: diagnostics.setSaveAnswerRecordings
                )
            )
            .accessibilityIdentifier("settings-save-recordings-toggle")

            hairline

            HangsConfigRow(
                label: "Export recordings",
                value: "\(diagnostics.savedRecordingCount)",
                valueColor: diagnostics.savedRecordingCount > 0 ? Theme.Hangs.Colors.rowValue : Theme.Hangs.Colors.muted,
                action: diagnostics.exportRecordings
            )
            .accessibilityIdentifier("settings-export-recordings-row")

            hairline

            HangsConfigRow(
                label: "Delete recordings",
                value: "",
                valueColor: Theme.Hangs.Colors.muted,
                showsChevron: false,
                action: diagnostics.deleteRecordings
            )
            .accessibilityIdentifier("settings-delete-recordings-row")
        }
        .onAppear(perform: diagnostics.refresh)
        .onReceive(
            NotificationCenter.default.publisher(for: AVAudioSession.routeChangeNotification)
                .receive(on: RunLoop.main)
        ) { _ in
            diagnostics.refreshRoute()
        }
    }

    /// #185 track C: where the sound goes right now and what voice processing
    /// a mic engine would get on it — the same fields the Sentry route log
    /// carries, so a car test can read them off the screen.
    private var audioRouteRow: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text("Audio route")
                .font(.hangsBody(16, weight: .semibold))
                .foregroundColor(Theme.Hangs.Colors.ink)
            Text(verbatim: diagnostics.audioRouteSummary)
                .font(.hangsMono(12, weight: .medium))
                .foregroundColor(Theme.Hangs.Colors.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 18)
        .padding(.vertical, 14)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("settings.audioRoute")
    }

    #if DEBUG
        private var developerGroup: some View {
            groupSection(label: "developer") {
                NavigationLink(value: AppRoute.debugLog) {
                    HangsConfigRow(
                        label: "View Logs",
                        value: "OSLogStore",
                        valueColor: Theme.Hangs.Colors.muted,
                        action: {}
                    )
                    .allowsHitTesting(false)
                }
                NavigationLink(value: AppRoute.voiceButtonGallery) {
                    HangsConfigRow(
                        label: "Voice buttons",
                        value: "#257",
                        valueColor: Theme.Hangs.Colors.muted,
                        action: {}
                    )
                    .allowsHitTesting(false)
                }
            }
        }
    #endif

    // MARK: - Building blocks

    private func groupSection<Content: View>(
        label: LocalizedStringKey,
        @ViewBuilder content: () -> Content
    ) -> some View {
        let inner = content()
        return VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
            HangsSectionLabel(text: label)
                .padding(.leading, Theme.Hangs.Spacing.md)
            HangsCard {
                VStack(spacing: 0) {
                    inner
                }
            }
        }
    }

    private var hairline: some View {
        Rectangle()
            .fill(Theme.Hangs.Colors.hairline)
            .frame(height: 1)
            .padding(.leading, Theme.Hangs.Spacing.md)
    }

    private var appVersion: String {
        (Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String) ?? "1.0.0"
    }
}

#if DEBUG
    struct SettingsView_Previews: PreviewProvider {
        static var previews: some View {
            NavigationStack {
                SettingsView(viewModel: .preview)
                    .environmentObject(AppState())
                    .environmentObject(NavigationModel())
            }
        }
    }
#endif

// MARK: - Private helpers
