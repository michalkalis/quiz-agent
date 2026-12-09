//
//  HomeAIDisclosure.swift
//  Hangs
//
//  #257.6: the start setup used to carry the AI services disclosure on a new
//  player's first screen (App Review 5.1.2(i), #209: spoken answers and typed
//  pack topics go to third-party AI services, and going on is the consent).
//  With the setup gone, Home carries the note under Start until the player
//  starts a quiz or joins a game, which records the consent
//  (`AIProcessingConsent`, read by ContentView). Players who consented before
//  never see it.
//

import SwiftUI

struct HomeAIDisclosure: View {
    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(spacing: 0) {
            Text("Your answers and pack topics are processed by third-party AI services. By continuing, you agree.")
                .font(.hangsCaption)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("home.aiDisclosure")
            Button("Privacy Policy") { openURL(Config.privacyPolicyURL) }
                .font(.hangsCaption.weight(.semibold))
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .frame(minHeight: 44)
                .contentShape(.rect)
                .accessibilityIdentifier("home.privacyPolicy")
        }
        .frame(maxWidth: .infinity)
    }
}
