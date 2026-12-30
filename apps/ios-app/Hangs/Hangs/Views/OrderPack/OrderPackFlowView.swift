//
//  OrderPackFlowView.swift
//  Hangs
//
//  The whole custom-pack purchase flow as ONE modal sheet (#138). The old
//  Settings → push(form) → push(progress) chain let the system back button
//  land the user on the form again *after* they had ordered — one tap away
//  from paying twice. Here every step is a state of the same sheet, and the
//  only way back to the form is from the payment summary, before submit.
//
//  Dismissing the sheet is not cancelling: the view model keeps polling behind
//  it, so reopening shows live progress (or the finished pack).
//

import SwiftUI

struct OrderPackFlowView: View {
    @ObservedObject var viewModel: OrderPackViewModel
    /// Voice input for the topic prompt, on the app's shared audio + STT.
    @StateObject private var dictation: TextDictation
    /// #117: lets "Start" press the ready pack's button. Nil inside a game
    /// together, where that button only returns to the picker.
    private let voiceStart: QuizViewModel?
    /// Play the delivered pack by its packId (ContentView.playPack).
    let onPlayPack: (String) -> Void
    /// Close the sheet. Owned by the presenter so quiz-start teardown and the
    /// X button flip exactly the same flag.
    let onClose: () -> Void

    /// `voice`/`networkService` nil (previews, snapshots) hides the mic.
    init(
        viewModel: OrderPackViewModel,
        voice: FeedbackVoiceServices? = nil,
        networkService: NetworkServiceProtocol? = nil,
        voiceStart: QuizViewModel? = nil,
        onPlayPack: @escaping (String) -> Void,
        onClose: @escaping () -> Void
    ) {
        self.viewModel = viewModel
        _dictation = StateObject(wrappedValue: TextDictation(voice: voice, networkService: networkService))
        self.voiceStart = voiceStart
        self.onPlayPack = onPlayPack
        self.onClose = onClose
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: Theme.Hangs.Spacing.lg) {
                    switch viewModel.state {
                    case .editing:
                        OrderPackFormStep(viewModel: viewModel, dictation: dictation)
                    case .confirming:
                        OrderPackSummaryStep(viewModel: viewModel)
                    case .submitting:
                        OrderPackPreparingStep(progress: nil, onDismiss: onClose)
                    case let .polling(snapshot):
                        // #182: the first batch makes the pack playable long
                        // before the order is delivered — offer "Start quiz"
                        // right there. The poll keeps running behind this
                        // screen, so the count grows and the order still
                        // reaches `.delivered`.
                        if let playable = viewModel.playableSnapshot {
                            readyStep(playable)
                        } else {
                            OrderPackPreparingStep(
                                progress: snapshot?.job.map { Double($0.progress) / 100 },
                                onDismiss: onClose
                            )
                        }
                    case let .delivered(snapshot):
                        readyStep(snapshot)
                    case .stillPreparing:
                        OrderPackStillPreparingStep(onClose: onClose)
                    case let .failed(message, retryable):
                        OrderPackFailedStep(
                            message: message,
                            isRetryable: retryable,
                            onRetry: { Task { await viewModel.retry() } },
                            onClose: onClose
                        )
                    }
                }
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .padding(.vertical, Theme.Hangs.Spacing.lg)
            }
            .safeAreaBar(edge: .bottom) {
                if viewModel.state == .confirming {
                    OrderPackPayButton(viewModel: viewModel)
                }
            }
            .scrollBounceBehavior(.basedOnSize)
            .scrollIndicators(.hidden)
            .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
            .navigationTitle(navigationTitle)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                // Back exists ONLY on the payment summary — after submit there
                // is no route back to the form for this order.
                if viewModel.state == .confirming {
                    ToolbarItem(placement: .topBarLeading) {
                        Button {
                            viewModel.backToEdit()
                        } label: {
                            Image(systemName: "chevron.left")
                                .font(.system(size: 16, weight: .semibold))
                                .foregroundColor(Theme.Hangs.Colors.ink)
                        }
                        .accessibilityLabel("Back")
                        .accessibilityIdentifier("orderPack.back")
                    }
                }
                if viewModel.allowsInteractiveDismiss {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button(action: onClose) {
                            Image(systemName: "xmark")
                                .font(.system(size: 15, weight: .semibold))
                                .foregroundColor(Theme.Hangs.Colors.muted)
                        }
                        .accessibilityLabel("Close")
                        .accessibilityIdentifier("orderPack.close")
                    }
                }
            }
        }
        // Only the in-flight purchase blocks the swipe — dismissing mid-payment
        // would leave the user unsure whether they were charged.
        .interactiveDismissDisabled(!viewModel.allowsInteractiveDismiss)
        // The launch fetch often meets a cold pack API; retry when the sheet
        // opens so a stale language list doesn't stick for the session.
        .task { await viewModel.refreshOrderLanguages() }
        // Every dismissal path releases the shared mic. No-op when idle.
        .onDisappear { Task { await dictation.stop() } }
    }

    /// The ready screen, shared by a delivered pack and a still-generating one
    /// (#182) so both start the quiz through exactly the same path.
    private func readyStep(_ snapshot: OrderSnapshot) -> some View {
        OrderPackReadyStep(
            packId: snapshot.packId,
            isStillGenerating: snapshot.isStillGenerating,
            readyCount: snapshot.readyCount,
            targetCount: snapshot.targetCount,
            factCheck: snapshot.factCheckSummary,
            voice: voiceStart.map { PackStartVoice(viewModel: $0, screen: .orderReady) },
            onPlayPack: { packId in
                // Close first: the sheet must not survive the quiz start it
                // triggers.
                onClose()
                onPlayPack(packId)
            },
            onClose: onClose
        )
    }

    private var navigationTitle: LocalizedStringKey {
        switch viewModel.state {
        case .editing: return "New pack"
        case .confirming: return "Summary"
        case .submitting, .polling, .stillPreparing, .delivered: return "Your pack"
        case .failed: return "Something went wrong"
        }
    }
}

#if DEBUG
    #Preview {
        OrderPackFlowView(
            viewModel: OrderPackViewModel(service: MockPackOrderService()),
            onPlayPack: { _ in },
            onClose: {}
        )
    }
#endif
