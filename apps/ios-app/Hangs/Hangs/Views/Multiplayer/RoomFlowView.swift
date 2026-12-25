//
//  RoomFlowView.swift
//  Hangs
//
//  #212: the whole game together, full screen over Home. The screen follows
//  the room's state; ✕ leaves (a host ends the game for everyone).
//

import SwiftUI

struct RoomFlowView: View {
    @Environment(\.scenePhase) private var scenePhase
    @ObservedObject var viewModel: RoomViewModel
    @State private var confirmingLeave = false
    @State private var showingRules = false
    @State private var reportPresentation: QuestionReportPresentation?
    /// #232 (5A): the host's packs for "What we play".
    var packs: MyPacksViewModel?
    var createPack: MyPacksCreatePack?
    /// #255: the ⋯ menu's "Report question" for every player; nil = no row.
    var reportEntry: QuestionReportEntry?
    /// The thank-you must show over this full-screen cover, not behind it.
    var reportOutbox: QuestionReportOutbox?
    let onShowPlans: () -> Void
    let onClose: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            topBar
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .overlay(alignment: .top) {
            if let reportOutbox { QuestionReportNoticeHost(outbox: reportOutbox) }
        }
        .dynamicTypeSize(...QuizTypeSize.screenCap)
        .onChange(of: scenePhase) { _, phase in
            switch phase {
            case .background: viewModel.appMovedToBackground()
            case .active: viewModel.appBecameActive()
            default: break
            }
        }
        .alert(
            "Something went wrong",
            isPresented: Binding(get: { viewModel.errorMessage != nil }, set: { if !$0 { viewModel.errorMessage = nil } }),
            presenting: viewModel.errorMessage
        ) { _ in
            Button("OK", role: .cancel) {}
        } message: { message in
            Text(verbatim: message)
        }
        .alert(
            "No free questions left",
            isPresented: Binding(
                get: { viewModel.showsQuotaReached && viewModel.screen == .lobby },
                set: { if !$0 { viewModel.quotaReached = false } }
            )
        ) {
            Button("Get Trubbo Plus", action: showPlans)
            Button("OK", role: .cancel) {}
        } message: {
            Text("Your free questions for this month are used up. A game together uses your questions.")
        }
        .confirmationDialog(
            viewModel.isHost ? "End the game for everyone?" : "Leave the game?",
            isPresented: $confirmingLeave,
            titleVisibility: .visible
        ) {
            Button(viewModel.isHost ? "End game" : "Leave", role: .destructive, action: close)
        }
        // #255: no hold on the game, unlike solo: the room's clocks run on.
        .sheet(item: $reportPresentation) { presentation in
            QuestionReportSheet(viewModel: presentation.viewModel)
        }
        .sheet(isPresented: $showingRules) {
            RoomRulesSheet(viewModel: viewModel)
        }
        .sheet(isPresented: $viewModel.isAskingHostName) {
            RoomNameSheet(title: "Your name for the other players", initialName: "") { name in
                Task { await viewModel.confirmHostName(name) }
            }
            .presentationDetents([.height(Metrics.nameSheetHeight)])
        }
    }

    /// #249.4: while the game is played the bar is the solo quiz bar: ✕,
    /// then the speaker + pause pill and ⋯ (`RoomGameControls`); before and
    /// after it, ✕ and the title.
    private var topBar: some View {
        HStack {
            HangsNavChip(icon: "xmark", label: "Close", action: closeTapped)
                .accessibilityIdentifier("room.close")
            Spacer()
            if isPlaying {
                RoomGameControls(viewModel: viewModel, openRules: openRules, onReportQuestion: reportQuestionAction)
            } else {
                Text("Play together")
                    .font(.hangsOverline)
                    .textCase(.uppercase)
                    .foregroundStyle(Theme.Hangs.Colors.sectionLabel)
                Spacer()
                Color.clear.frame(width: Metrics.chipSide, height: Metrics.chipSide)
            }
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.vertical, Theme.Hangs.Spacing.xs)
        .overlay(alignment: .bottom) {
            if viewModel.connectionTrouble {
                Text("Connection is slow…")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.warning)
                    .offset(y: Theme.Hangs.Spacing.sm)
                    .accessibilityIdentifier("room.connection")
            }
        }
    }

    @ViewBuilder
    private var content: some View {
        switch viewModel.screen {
        case .start:
            RoomStartView(viewModel: viewModel)
        case .lobby:
            if viewModel.isHost {
                RoomLobbyHostView(viewModel: viewModel, packs: packs, createPack: createPack)
            } else {
                RoomLobbyGuestView(viewModel: viewModel)
            }
        case .question:
            RoomQuestionView(viewModel: viewModel)
        case .reveal:
            RoomRevealView(viewModel: viewModel, holdsResults: false)
        case .roundWait:
            RoomRevealView(viewModel: viewModel, holdsResults: true)
        case .awaitingQuestion:
            RoomAwaitingQuestionView(viewModel: viewModel)
        case .finished:
            RoomFinalView(viewModel: viewModel, onShowPlans: showPlans, onClose: close)
        case .ended:
            endedView
        }
    }

    private var endedView: some View {
        VStack(spacing: Theme.Hangs.Spacing.md) {
            Spacer()
            HangsHeroBlock(title: "This game has ended", subtitle: "The game is over, or you're no longer in the room.", titleFont: .hangsTitle)
            Spacer()
            HangsPrimaryButton(title: "Done", action: onClose)
                .accessibilityIdentifier("room.ended.done")
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.bottom, Theme.Hangs.Spacing.md)
        .accessibilityIdentifier("room.ended")
    }

    /// #213.8: the host changes the rules mid-game (under ⋯ since #249.4).
    private var isPlaying: Bool {
        switch viewModel.screen {
        case .question, .reveal, .roundWait, .awaitingQuestion: true
        default: false
        }
    }

    /// The question on screen (question or its reveal), reportable by host and guests.
    private var reportQuestionAction: (() -> Void)? {
        guard let reportEntry, let target = viewModel.reportTarget else { return nil }
        let screen: QuestionReportScreen = viewModel.screen == .question ? .question : .result
        return {
            guard let model = reportEntry.makeViewModel(target.question.id, target.question.question, screen) else { return }
            viewModel.questionReportOpened(screen: screen)
            reportPresentation = QuestionReportPresentation(viewModel: model)
        }
    }

    private func openRules() {
        showingRules = true
    }

    /// Nothing to lose before anyone joined or once it is over: close at once.
    private func closeTapped() {
        switch viewModel.screen {
        case .start, .finished, .ended: close()
        case .lobby where viewModel.isHost && viewModel.players.count <= 1: close()
        default: confirmingLeave = true
        }
    }

    private func close() {
        Task {
            await viewModel.leave()
            onClose()
        }
    }

    private func showPlans() {
        Task {
            await viewModel.leave()
            onShowPlans()
        }
    }

    private enum Metrics {
        static let chipSide: CGFloat = 44
        static let nameSheetHeight: CGFloat = 300
    }
}
