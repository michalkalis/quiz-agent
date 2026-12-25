//
//  HomeSetupSection+Voice.swift
//  Hangs
//
//  #257.4: the Voice tile's switch-on goes through the permission flow
//  (`HomeVoicePermission`); the line under the tiles says why voice stayed off.
//

import SwiftUI

extension HomeSetupSection {
    func toggleVoice() {
        tilesTouched = true
        viewModel.homeTileTouched()
        guard !viewModel.isHomeVoiceOn else {
            voicePermission.clearNotice()
            change { viewModel.setHomeVoice(false) }
            return
        }
        Task {
            if await voicePermission.requestVoiceOn() {
                change { viewModel.setHomeVoice(true) }
            }
        }
    }

    /// One calm line, with iOS Settings when iOS will not ask again.
    @ViewBuilder
    var voiceNotice: some View {
        if let notice = voicePermission.notice {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
                Text("Voice answers need the mic. Turn it on in Settings, or keep playing by typing your answers.")
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityIdentifier("home.voice.notice")
                if notice == .needsSettings {
                    Button("Open Settings") {
                        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                    }
                    .font(.hangsCaption.weight(.semibold))
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .frame(minHeight: 44)
                    .contentShape(.rect)
                    .accessibilityIdentifier("home.voice.openSettings")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, Theme.Hangs.Spacing.xs)
            .transition(reduceMotion ? .identity : .opacity)
        }
    }
}
