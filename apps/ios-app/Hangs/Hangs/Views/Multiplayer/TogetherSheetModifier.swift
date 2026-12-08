//
//  TogetherSheetModifier.swift
//  Hangs
//
//  #257.8: Home's Multiplayer sheet and the search for games nearby that keeps
//  the notice current, mounted on ContentView's root.
//

import SwiftUI

struct TogetherSheetModifier: ViewModifier {
    @ObservedObject var entry: TogetherEntry
    let sync: ContentView.TogetherSync
    let presentGame: (RoomViewModel) -> Void
    let sheetDismissed: () -> Void

    func body(content: Content) -> some View {
        content
            .sheet(isPresented: $entry.isSheetUp, onDismiss: sheetDismissed) {
                if let game = entry.room {
                    TogetherSheet(viewModel: game, onGameOpened: presentGame, onClose: { entry.isSheetUp = false })
                        .id(game.id)
                }
            }
            .onChange(of: sync, initial: true) { _, sync in
                entry.syncSearch(offered: sync.offered, homeShowing: sync.homeShowing)
            }
    }
}
