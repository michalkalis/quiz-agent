//
//  TogetherSheet.swift
//  Hangs
//
//  #257.8 (founder 2026-12-08): Home's Multiplayer sheet (was the Together tab,
//  #216.2) — how it works, games on this Wi-Fi and Host a game. Once the player
//  hosts or joins, the sheet goes and the game opens full screen (`RoomFlowView`).
//

import SwiftUI

struct TogetherSheet: View {
    @ObservedObject var viewModel: RoomViewModel
    /// Up while the host-name sheet is on screen: the game opens only after it
    /// has gone, never over a sheet that is still closing.
    @State private var isNameSheetUp = false
    let onGameOpened: (RoomViewModel) -> Void
    let onClose: () -> Void

    var body: some View {
        RoomStartView(viewModel: viewModel, onClose: onClose)
            .padding(.top, Theme.Hangs.Spacing.lg)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
            .onChange(of: viewModel.screen) { _, screen in
                if screen != .start, !isNameSheetUp { onGameOpened(viewModel) }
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
            .sheet(isPresented: $viewModel.isAskingHostName, onDismiss: nameSheetClosed) {
                RoomNameSheet(title: "Your name for the other players", initialName: "") { name in
                    Task { await viewModel.confirmHostName(name) }
                }
                .presentationDetents([.height(Metrics.nameSheetHeight)])
                .onAppear { isNameSheetUp = true }
            }
    }

    private func nameSheetClosed() {
        isNameSheetUp = false
        if viewModel.screen != .start { onGameOpened(viewModel) }
    }

    private enum Metrics {
        /// Same sheet as in `RoomFlowView`.
        static let nameSheetHeight: CGFloat = 300
    }
}
