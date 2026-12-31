//
//  PackStartButton.swift
//  Hangs
//
//  #117: "Start quiz" of a pack. While the app listens for "Start" it is
//  Home's living button; otherwise (voice off, several packs, covered) the
//  plain button it always was. It reports itself to the quiz view model only
//  while the player can see it.
//

import SwiftUI

/// What lets a pack's button be pressed by voice; nil in a game together,
/// previews and snapshots.
struct PackStartVoice {
    let viewModel: QuizViewModel
    let screen: PackVoiceScreen
    /// False while a sheet or an alert covers the button.
    var isUncovered = true
}

struct PackStartButton: View {
    let packId: String
    var height: CGFloat = 56
    /// True in a list of packs: many equal buttons, so none is the ink one.
    var inList = false
    let voice: PackStartVoice?
    let action: @MainActor () -> Void

    var body: some View {
        if let voice {
            SpokenPackStartButton(viewModel: voice.viewModel, voice: voice, packId: packId, height: height, inList: inList, action: action)
        } else {
            PlainPackStartButton(height: height, inList: inList, action: action)
        }
    }
}

private struct PlainPackStartButton: View {
    let height: CGFloat
    let inList: Bool
    let action: @MainActor () -> Void

    var body: some View {
        if inList {
            // a11y-id: call-site
            HangsSecondaryButton(title: "Start quiz", icon: "play.fill", height: height, onCard: true) { action() }
        } else {
            // a11y-id: call-site
            HangsPrimaryButton(title: "Start quiz", icon: "play.fill", height: height) { action() }
        }
    }
}

private struct SpokenPackStartButton: View {
    @ObservedObject var viewModel: QuizViewModel
    let voice: PackStartVoice
    let packId: String
    let height: CGFloat
    let inList: Bool
    let action: @MainActor () -> Void
    @State private var isOnScreen = false

    var body: some View {
        let state = viewModel.packStartLivingState(on: voice.screen)
        ZStack {
            if state == .idle {
                PlainPackStartButton(height: height, inList: inList, action: action)
            } else {
                CommandOrbLevel(meter: viewModel.commandInputLevel, rest: 0) { level in
                    // a11y-id: call-site
                    LivingVoiceButton(
                        title: "Start quiz", spokenTitle: "Start",
                        role: inList ? .secondary : .primary, state: state, level: level, onCard: inList, height: height
                    ) { action() }
                }
            }
        }
        .onScrollVisibilityChange(threshold: 0.5) { isOnScreen = $0 }
        .onChange(of: isOnScreen && voice.isUncovered ? packId : nil, initial: true) { _, offered in
            viewModel.setPackVoiceTarget(offered.map { PackVoiceTarget(packId: $0) { action() } }, on: voice.screen)
        }
        .onDisappear { viewModel.setPackVoiceTarget(nil, on: voice.screen) }
    }
}
