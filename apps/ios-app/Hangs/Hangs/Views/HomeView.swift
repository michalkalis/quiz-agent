//
//  HomeView.swift
//  Hangs
//
//  Home — #194 C1 "Sklo nad kartami" (canvas R-Home), sections reordered by
//  the founder on 2026-10-13 (canvas "Home: poradie a plán", A + C + P1):
//  the quiz (category deck and its three setting pills) and my packs under
//  the same section label (#216.3: your plan moved to Profile); the slim
//  command bar and Start stay pinned at the bottom. #216.2 (founder 2026-10-30, P2): the logo is the
//  navigation bar's large title; on scroll the system swaps it for the
//  inline title "Play" (a `.title` logo item showed at rest too, so none).
//  Start is a bar over the content, which scrolls under it.
//  #236 (canvas „B · rozpracované“ F1–F4): the switch "Kvíz | S deťmi" on top
//  turns Home into the family version while the server lists topics: the
//  deck shows the age band's topics, Vek and Téma replace Náročnosť and
//  Kategórie, Start reads "Štart s deťmi" under the line that the adult
//  answers; the daily challenge, "Choose several" and Quick quiz hide.
//  TestFlight build 90 (variant A1, founder 2026-11-21): a gear at the top
//  opens Settings, and one grouped list under the deck (quiz language,
//  difficulty, number of questions, Quick quiz) replaces the three pills and
//  the loose toggle row.
//  #253 (founder 2026-11-29/30): the start setup before Home asks who plays,
//  the pace and the sound; Home keeps the deck, Language and Difficulty, and
//  the card "How you play" under them opens the rest. The switch
//  "Kvíz | S deťmi" moved into that card's sheet. 2026-12-01: Language and
//  Difficulty moved into that sheet too; with kids Vek and Téma stay here.
//  #257.3 (founder 2026-12-08, live design variant A): Home is the game setup
//  screen. Two tiles (Voice, Timed), one card of rows (With kids, Category,
//  Difficulty, Time per question, Volume), "All game settings" in place and
//  Start as the living voice button. The card deck and the "How you play"
//  card and sheet are gone.
//

import SwiftUI

struct HomeView: View {
    @Environment(\.locale) private var locale
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var showingCategoryPicker = false
    /// A tile was touched in this launch (the store remembers it for the next).
    @State private var touchedTileNow = false
    @ObservedObject var viewModel: QuizViewModel
    /// #141: injected from ContentView so Home can list the account's custom
    /// packs — the app's one long-lived list model (#208.5). Nil (inspector
    /// tests / previews that don't exercise the packs section) renders Home
    /// without the section.
    var myPacks: MyPacksViewModel?
    /// #193 task 193.9: source of the server notice. Nil in inspector tests and
    /// previews, which then render Home without it.
    var appConfig: AppConfigStore?
    /// #205: today's daily challenge. Nil (inspector tests, previews) — or the
    /// server switch off — renders Home without the card.
    var dailyChallenge: DailyChallengeViewModel?
    /// #232: a friend's quiz link; nil (inspector tests, previews) renders Home
    /// without the first-launch paste row.
    var sharedQuiz: SharedQuizInbox?
    /// Opens the custom-pack order sheet. Nil in inspector tests and previews,
    /// which then render Home without the create card.
    var onCreatePack: (() -> Void)?
    /// Pushes Settings from the gear. Nil in inspector tests and previews,
    /// where the gear does nothing.
    var onOpenSettings: (() -> Void)?

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.Hangs.Spacing.xl) {
                if let appConfig {
                    UpdateAvailableCard(store: appConfig)
                    AppNoticeBanner(store: appConfig)
                }

                HomeSetupSection(viewModel: viewModel, tilesTouched: tilesTouched, openCategories: { showingCategoryPicker = true })

                // #232: the first launch's "quiz link from a friend?" row.
                if let appConfig, let sharedQuiz {
                    HomeSharedQuizPasteRow(inbox: sharedQuiz, appConfig: appConfig)
                }

                // #205.4: the daily challenge opens the page.
                // #236: it is for adults, so the family version leaves it out.
                if let appConfig, let dailyChallenge, !viewModel.isFamilyModeOn {
                    HomeDailyChallengeSection(
                        appConfig: appConfig,
                        viewModel: dailyChallenge,
                        language: Language.selectable(viewModel.settings.language).id,
                        isStarting: viewModel.isStartingDailyChallenge,
                        isStartDisabled: viewModel.quizState == .startingQuiz,
                        voiceOnly: viewModel.usesVoiceOnlyLimit,
                        onPlay: startDailyChallenge
                    )
                }

                // #141: pick-and-play entry for owned custom packs, plus
                // the always-on "Create your own pack" row.
                if let myPacks {
                    HomePacksSection(
                        viewModel: myPacks,
                        createPack: createPackEntry,
                        quizStart: packQuizStart,
                        onSendPack: sendPackAction,
                        onPlayPack: startPack
                    )
                }

                // #96 P3: the "Image questions" toggle is hidden until
                // image content ships (founder, 2026-07-12). Wiring
                // stays; only the UI is gated behind a Config flag.
                if Config.imageQuestionsToggleVisible {
                    HangsCard { imageQuestionsRow }
                }
            }
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.sm)
        }
        .scrollBounceBehavior(.basedOnSize)
        .safeAreaBar(edge: .bottom) { bottomBar }
        .toolbar {
            ToolbarItem(placement: .largeTitle) {
                HangsBrandMark()
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            ToolbarItem(placement: .topBarTrailing) { settingsButton }
        }
        .navigationTitle(Self.navigationTitle(in: locale))
        .navigationBarTitleDisplayMode(.large)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .onAppear {
            viewModel.refreshAudioDevices()
            Task { await viewModel.refreshUsage() }
        }
        .task(id: familyTopicsRequest) {
            await viewModel.refreshFamilyTopics(enabled: familyTopicsRequest.enabled, language: familyTopicsRequest.language)
        }
        .task(id: extraCategoriesRequest) {
            await viewModel.refreshExtraCategories(enabled: extraCategoriesRequest.enabled, language: extraCategoriesRequest.language)
        }
        .sheet(isPresented: $viewModel.showingFamilyBandSheet) {
            FamilyBandSheet(
                bands: viewModel.familyBands,
                selected: viewModel.familySettings.band,
                onSelect: viewModel.selectFamilyBand,
                onClose: viewModel.dismissFamilyBandSheet
            )
        }
        .sheet(isPresented: $viewModel.showingMicrophonePicker) {
            AudioDevicePickerView(viewModel: viewModel)
        }
        .sheet(isPresented: $showingCategoryPicker) {
            HomeCategoryPicker(
                categories: $viewModel.settings.categories,
                includeLocalQuestions: $viewModel.settings.includeLocalQuestions,
                extras: viewModel.extraCatalog
            )
        }
    }

    /// The inline title that replaces the logo on scroll (#216.2). The bar
    /// draws it outside the view's locale, so a `Text` key came out in the
    /// phone's language ("Play" in a Slovak app, TestFlight build 90); it is
    /// resolved in the screen's locale instead, like the tab label.
    static func navigationTitle(in locale: Locale) -> String {
        var title = LocalizedStringResource("Play", comment: "Tab bar: the tab with the quiz (Home)")
        title.locale = locale
        return String(localized: title)
    }

    /// The Start button; Home has no voice commands (#224). #236: in the
    /// family version the line that the adult answers sits above it.
    private var bottomBar: some View {
        VStack(spacing: Theme.Hangs.Spacing.xs) {
            if viewModel.isFamilyModeOn {
                Text("You answer, the kids guess along with you.")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityIdentifier("home.family.adultAnswers")
            }
            startQuizButton
        }
        .animation(reduceMotion ? nil : .snappy(duration: 0.4), value: viewModel.isFamilyModeOn)
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.vertical, Theme.Hangs.Spacing.sm)
    }

    // MARK: - Family mode (#236)

    /// What the topics fetch depends on: the server switch and the quiz language.
    private struct FamilyTopicsRequest: Equatable {
        let enabled: Bool
        let language: String
    }

    private var familyTopicsRequest: FamilyTopicsRequest {
        FamilyTopicsRequest(
            enabled: appConfig?.familyModeEnabled == true,
            language: Language.selectable(viewModel.settings.language).id
        )
    }

    /// #242: what the extra categories fetch depends on: the server switch and the quiz language.
    private var extraCategoriesRequest: FamilyTopicsRequest {
        FamilyTopicsRequest(
            enabled: appConfig?.extraCategoriesEnabled == true,
            language: Language.selectable(viewModel.settings.language).id
        )
    }

    /// The pack whose start is running spins: the start request names it
    /// (#200), so a library start never spins a pack card.
    private var packQuizStart: HomePacksSection.QuizStart {
        HomePacksSection.QuizStart(
            isInFlight: viewModel.quizState == .startingQuiz,
            packId: viewModel.activePackId
        )
    }

    private func startPack(_ pack: PackPlay) {
        viewModel.beginQuizStart(pack: pack)
    }

    /// #232: "Send to a friend" in a finished pack's menu, with the switch on.
    private var sendPackAction: ((OrderSnapshot) -> Void)? {
        guard appConfig?.sharedQuizEnabled == true else { return nil }
        return sendPack
    }

    private func sendPack(_ order: OrderSnapshot) {
        guard let packId = order.packId else { return }
        viewModel.sendPack(packId: packId)
    }

    private func startDailyChallenge(_ day: DailyChallengeDay) {
        viewModel.beginDailyChallenge(day: day)
    }

    private var createPackEntry: HomePacksSection.CreatePackEntry? {
        guard let appConfig, let onCreatePack else { return nil }
        return HomePacksSection.CreatePackEntry(appConfig: appConfig, action: onCreatePack)
    }

    /// Whether the attention animation of the tiles is spent.
    private var tilesTouched: Binding<Bool> {
        Binding(
            get: { touchedTileNow || viewModel.persistenceStore.homeTilesTouched },
            set: { touchedTileNow = $0 }
        )
    }

    private var settingsButton: some View {
        Button {
            onOpenSettings?()
        } label: {
            Label("Settings", systemImage: "gearshape")
                .labelStyle(.iconOnly)
        }
        .accessibilityIdentifier("home.settings")
    }

    // MARK: - Start Quiz / Cancel (quiz-start in-button loading)

    // While `.startingQuiz` is in flight, the button flips to a still-tappable
    // "Cancel" control (spinner + xmark) instead of `isLoading` (which both
    // spins AND disables — Home now stays on screen during the start, per
    // ContentView routing, so cancelling mid-start must remain reachable).
    @ViewBuilder
    private var startQuizButton: some View {
        if viewModel.quizState == .startingQuiz {
            HangsPrimaryButton(
                title: "Cancel",
                icon: "xmark",
                showsSpinner: true
            ) {
                viewModel.cancelQuizStart()
            }
            .accessibilityIdentifier("home.cancelStart")
        } else if viewModel.isFamilyModeOn {
            // #236: the mode is remembered, so Start names it (founder 2026-11-18).
            LivingVoiceButton(
                title: "Start with kids",
                state: viewModel.familyRound == nil ? .disabled : .idle
            ) {
                viewModel.beginFamilyStart()
            }
            .frame(height: Metrics.startHeight)
            .accessibilityIdentifier("home.startFamily")
        } else {
            // #174 (founder 2026-09-09): "Start" — the title IS the voice command.
            // #257.3: the living voice button; it only listens from #257.5 on.
            LivingVoiceButton(title: "Start") {
                viewModel.beginQuizStart()
            }
            .frame(height: Metrics.startHeight)
            .accessibilityIdentifier("home.startQuiz")
        }
    }

    private enum Metrics {
        /// The living button's orb fills whatever height it is offered, so Start is given its own.
        static let startHeight: CGFloat = 56
    }

    /// Fraction of the free quota still available (drives the track fill).
    static func quotaFraction(_ usage: UsageInfo) -> Double {
        guard let remaining = usage.remaining, let limit = usage.questionsLimit,
              limit > 0
        else { return 0 }
        return min(1, max(0, Double(remaining) / Double(limit)))
    }

    /// "resets in 3 days" — rounds up so it never promises a reset earlier
    /// than it happens. Nil when the backend timestamp doesn't parse.
    static func resetCountdown(_ usage: UsageInfo, now: Date = Date()) -> String? {
        guard let reset = usage.resetDate else { return nil }
        let seconds = reset.timeIntervalSince(now)
        guard seconds > 3600 else {
            return String(localized: "resets soon", bundle: .interface, locale: .interface, comment: "Home quota card: free questions reset in under an hour")
        }
        if seconds >= 86400 {
            let days = Int((seconds / 86400).rounded(.up))
            return days == 1
                ? String(localized: "resets in 1 day", bundle: .interface, locale: .interface, comment: "Home quota card: one day until the free-question reset")
                : String(localized: "resets in \(days) days", bundle: .interface, locale: .interface, comment: "Home quota card: days until the free-question reset")
        }
        let hours = Int((seconds / 3600).rounded(.up))
        return String(localized: "resets in \(hours) hours", bundle: .interface, locale: .interface, comment: "Home quota card: hours until the free-question reset")
    }

    // #68: image questions are fun but unsuitable while driving — user-selectable
    // per session on Home, default OFF (founder decision 6, 2026-07-05).
    private var imageQuestionsRow: some View {
        HangsToggleRow(
            label: "Image questions",
            isOn: $viewModel.settings.includeImageQuestions
        )
        .accessibilityIdentifier("home-image-questions-toggle")
    }
}

#if DEBUG
    #Preview {
        NavigationStack {
            HomeView(viewModel: QuizViewModel.preview, myPacks: MyPacksViewModel(service: MockPackOrderService()))
        }
    }
#endif
