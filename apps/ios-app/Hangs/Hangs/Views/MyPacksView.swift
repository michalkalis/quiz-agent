//
//  MyPacksView.swift
//  Hangs
//
//  Lists the account's custom-pack orders (issue #95), newest-first. A delivered
//  row offers "Start quiz" to play that pack; a failed row offers "Try again"
//  (#146), which is the only recovery path once the order flow's own retry has
//  been torn down. Listing requires an account bearer;
//  without one the pack-api returns 401 and we show a graceful sign-in empty
//  state instead of crashing. List state + keep-fresh refresh live in
//  MyPacksViewModel (issue #137). #194 C8: card rows with a mini pack deck.
//

import SwiftUI

struct MyPacksView: View {
    /// #208.5: the app's one list model (AppState), shared with Home.
    @ObservedObject private var viewModel: MyPacksViewModel
    @State private var showingOrderFlow = false
    /// Play a delivered pack.
    let onPlayPack: (PackPlay) -> Void
    /// #194 C8: the "Create a pack" entry at the bottom of the list (canvas
    /// Bg-MyPacks). Nil in tests and previews, which render the list alone.
    let createPack: MyPacksCreatePack?
    /// #117: lets "Start" press the one Start quiz button of the list.
    private let voiceStart: QuizViewModel?

    init(
        viewModel: MyPacksViewModel, onPlayPack: @escaping (PackPlay) -> Void,
        createPack: MyPacksCreatePack? = nil, voiceStart: QuizViewModel? = nil
    ) {
        self.viewModel = viewModel
        self.onPlayPack = onPlayPack
        self.createPack = createPack
        self.voiceStart = voiceStart
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.Hangs.Spacing.md) {
                if viewModel.isLoading {
                    ProgressView()
                        .tint(Theme.Hangs.Colors.action)
                        .frame(maxWidth: .infinity)
                        .padding(.top, 40)
                } else if viewModel.orders.isEmpty {
                    emptyState
                } else {
                    ForEach(viewModel.orders) { order in
                        orderRow(order)
                    }
                }
            }
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.vertical, Theme.Hangs.Spacing.lg)
        }
        .safeAreaInset(edge: .bottom) {
            if let createPack {
                MyPacksCreateButton(appConfig: createPack.appConfig, action: presentOrderFlow)
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
                    .padding(.bottom, Theme.Hangs.Spacing.xs)
            }
        }
        // The list's own sheet (not the Settings one): My packs is also
        // reached from Home, where Settings is not on the stack. The order
        // view model lives on AppState, so a running order survives closing.
        .sheet(isPresented: $showingOrderFlow) {
            if let createPack {
                OrderPackFlowView(
                    viewModel: createPack.orderViewModel,
                    voiceStart: voiceStart,
                    onPlayPack: { onPlayPack(PackPlay(packId: $0, questionCount: nil)) },
                    onClose: { showingOrderFlow = false }
                )
            }
        }
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .navigationTitle("My packs")
        .navigationBarTitleDisplayMode(.inline)
        .task { await viewModel.start() }
        .refreshable { await viewModel.refresh() }
        .alert(
            "Couldn't restart the pack",
            isPresented: Binding(
                get: { viewModel.retryErrorMessage != nil },
                set: { if !$0 { viewModel.retryErrorMessage = nil } }
            ),
            presenting: viewModel.retryErrorMessage
        ) { _ in
            Button("OK", role: .cancel) { viewModel.retryErrorMessage = nil }
        } message: { message in
            Text(message)
        }
    }

    // MARK: - Rows

    /// #194 C8 (canvas Dec-Now-Packs): each order as a white card with its
    /// pack drawn as a small deck in its colour (the count on the front card), status
    /// caps, title, and the one action the order allows.
    private func orderRow(_ order: OrderSnapshot) -> some View {
        HangsCard(padding: EdgeInsets(top: 14, leading: 14, bottom: 14, trailing: 16)) {
            HStack(alignment: .top, spacing: Theme.Hangs.Spacing.md) {
                PackMiniDeck(label: deckLabel(order), style: Theme.Hangs.Category.style(forPack: order.colorKey))
                    .opacity(order.isFailure ? 0.4 : 1)

                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                    // A finished pack says so with its Start button.
                    if !order.isDelivered {
                        Text(verbatim: order.statusLabel)
                            .font(.hangsOverline)
                            .textCase(.uppercase)
                            .foregroundStyle(order.isFailure ? Theme.Hangs.Colors.error : Theme.Hangs.Colors.blueText)
                            .accessibilityIdentifier("myPacks.status")
                    }
                    Text(verbatim: order.displayTitle)
                        .font(.hangsHeading)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                        .lineLimit(1)
                        .truncationMode(.tail)
                    if order.topic != nil {
                        Text(verbatim: Language.forCode(order.language)?.nativeName ?? order.language.uppercased())
                            .font(.hangsCaption)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .accessibilityIdentifier("myPacks.language")
                    }
                    if let progress = viewModel.progress(of: order) {
                        Text("Played \(progress.played) / \(progress.total)")
                            .font(.hangsCaption)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .accessibilityIdentifier("myPacks.progress")
                    }

                    // #182: a pack is playable from its FIRST persisted batch, so an
                    // order still `in_progress` with a packId plays now and keeps
                    // growing behind the player.
                    if order.isStillGenerating {
                        Text("\(order.readyCount) of \(order.targetCount) questions ready. The rest keeps generating while you play.")
                            .font(.hangsBody)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .fixedSize(horizontal: false, vertical: true)
                            .accessibilityIdentifier("myPacks.readyCount")
                        readyBar(order)
                    }

                    actions(order)
                        .padding(.top, Theme.Hangs.Spacing.xs)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    @ViewBuilder
    private func actions(_ order: OrderSnapshot) -> some View {
        if order.isPlayable, let pack = order.packPlay {
            PackStartButton(packId: pack.packId, height: 48, inList: true, voice: packVoice) { onPlayPack(pack) }
                .accessibilityIdentifier("myPacks.startQuiz")
        } else if order.isRetryable {
            // #146: the ONLY in-app way back for a paid order that failed
            // server-side. The order flow's own "Try again" is gone the
            // moment the user starts a quiz or relaunches, so without this
            // row the money is spent and the pack is unrecoverable.
            // pending/in_progress rows get nothing (the backend 409s a
            // retry there); refunded gets nothing (nothing left to run).
            HangsSecondaryButton(title: "Try again", icon: "arrow.clockwise", height: 48) {
                Task { await viewModel.retry(orderId: order.orderId) }
            }
            .accessibilityIdentifier("myPacks.retry")
            .disabled(viewModel.retryingOrderIds.contains(order.orderId))
        }
    }

    /// #117: with several playable packs the word would have to guess, so
    /// nothing listens; a sheet or the retry alert over the list stops it too.
    private var packVoice: PackStartVoice? {
        guard viewModel.onlyPlayablePack != nil else { return nil }
        return voiceStart.map {
            PackStartVoice(
                viewModel: $0, screen: .myPacks,
                isUncovered: !showingOrderFlow && viewModel.retryErrorMessage == nil
            )
        }
    }

    private func readyBar(_ order: OrderSnapshot) -> some View {
        let fraction = order.targetCount > 0 ? Double(order.readyCount) / Double(order.targetCount) : 0
        return Capsule()
            .fill(Theme.Hangs.Colors.track)
            .frame(height: Metrics.barHeight)
            .overlay(alignment: .leading) {
                // In an overlay, so measuring the bar never feeds its layout.
                GeometryReader { proxy in
                    Capsule()
                        .fill(Theme.Hangs.Colors.accentPrimary)
                        .frame(width: proxy.size.width * min(1, max(0, fraction)))
                }
            }
            .padding(.top, Theme.Hangs.Spacing.xxs)
            .accessibilityHidden(true)
    }

    /// The count printed on the front card: what was ordered once it is
    /// ready, what is ready so far while it generates, "!" when it failed.
    private func deckLabel(_ order: OrderSnapshot) -> String {
        if order.isFailure { return "!" }
        if order.isPlayable, !order.isStillGenerating { return "\(order.targetCount)" }
        return "\(order.readyCount)"
    }

    private enum Metrics {
        static let barHeight: CGFloat = 6
        static let drawingWidth: CGFloat = 128
        static let drawingHeight: CGFloat = 96
    }

    /// #200: the sign-in prompt is for a signed-out user only. Any other
    /// failed load (offline, cold pack API) says so and offers Retry, with
    /// Home's wording and behaviour.
    @ViewBuilder
    private var emptyState: some View {
        if viewModel.needsSignIn {
            emptyMessage(
                drawing: "state-packs-signin",
                title: "Sign in to see your packs",
                detail: "Your ordered packs appear here once you're signed in."
            )
            .accessibilityIdentifier("myPacks.signIn")
        } else if viewModel.loadFailed {
            VStack(spacing: Theme.Hangs.Spacing.md) {
                emptyMessage(drawing: "state-packs-offline", title: "Couldn't load your packs", detail: nil)
                HangsSecondaryButton(title: "Retry", icon: "arrow.clockwise", height: 48) {
                    Task { await viewModel.retryLoad() }
                }
                .accessibilityIdentifier("myPacks.retryLoad")
            }
            .accessibilityIdentifier("myPacks.loadFailed")
        } else {
            emptyMessage(drawing: "state-packs-empty", title: "No packs yet", detail: "Create a pack to see it here.")
                .accessibilityIdentifier("myPacks.empty")
        }
    }

    /// #254.15: each state carries its house drawing (docs/design/illustrations/app-states/)
    /// at 4/3 of its 96x72 canvas; the asset has its own dark-mode version.
    private func emptyMessage(drawing: String, title: LocalizedStringKey, detail: LocalizedStringKey?) -> some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            Image(decorative: drawing)
                .resizable()
                .scaledToFit()
                .frame(width: Metrics.drawingWidth, height: Metrics.drawingHeight)
                .accessibilityHidden(true)
            Text(title)
                .font(.hangsLabel)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .multilineTextAlignment(.center)
            if let detail {
                Text(detail)
                    .font(.hangsBody)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .multilineTextAlignment(.center)
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 40)
    }

    /// Same entry as Settings › Create a pack: a fresh form, or the order
    /// still running from last time (`prepareForPresentation`).
    private func presentOrderFlow() {
        guard let createPack else { return }
        createPack.orderViewModel.prepareForPresentation(defaultLanguage: createPack.defaultLanguage)
        showingOrderFlow = true
    }
}

/// What My packs needs to open the order flow (#194 C8).
struct MyPacksCreatePack {
    let orderViewModel: OrderPackViewModel
    let appConfig: AppConfigStore
    /// The quiz language the form preselects (as in Settings).
    let defaultLanguage: String
}

/// Glass "Create a pack" bar at the bottom of My packs (canvas Bg-MyPacks).
/// Disabled with the reason while ordering is paused on the server, like the
/// Settings row (#193 task 193.9).
private struct MyPacksCreateButton: View {
    @ObservedObject var appConfig: AppConfigStore
    let action: () -> Void

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.xxs) {
            Button(action: action) {
                HStack(spacing: Theme.Hangs.Spacing.sm) {
                    Image(systemName: "plus")
                        .font(.hangsBody.weight(.bold))
                        .foregroundStyle(Theme.Hangs.Colors.textOnAction)
                        .frame(width: Metrics.badge, height: Metrics.badge)
                        .background(Circle().fill(Theme.Hangs.Colors.action))
                        .accessibilityHidden(true)
                    Text("Create a pack")
                        .font(.hangsLabel)
                        .foregroundStyle(Theme.Hangs.Colors.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                }
                .padding(.horizontal, Theme.Hangs.Spacing.lg)
                .frame(maxWidth: .infinity, minHeight: Metrics.height)
                .glassEffect(.regular.interactive(), in: Capsule())
            }
            .buttonStyle(.plain)
            .disabled(!appConfig.ordersEnabled)
            .opacity(appConfig.ordersEnabled ? 1 : 0.5)
            .accessibilityIdentifier("myPacks.createPack")

            if !appConfig.ordersEnabled {
                Text("Ordering is paused for now.")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
            }
        }
    }

    private enum Metrics {
        static let height: CGFloat = 60
        static let badge: CGFloat = 30
    }
}

#if DEBUG
    #Preview {
        NavigationStack {
            MyPacksView(viewModel: MyPacksViewModel(service: MockPackOrderService()), onPlayPack: { _ in })
        }
    }
#endif
