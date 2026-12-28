//
//  VoiceExplanationSheet.swift
//  Hangs
//
//  #257.4: the app's own words before iOS asks for the microphone and speech
//  recognition, shown when the player turns "Voice" on at Home. Same layout as
//  the microphone explanation (`MicrophoneExplanationSheet`), with the Voice
//  tile's picture; one primary button, one quiet "Not now".
//

import SwiftUI

struct VoiceExplanationSheet: View {
    let onContinue: () -> Void
    let onNotNow: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            // #240.3: half of a small phone is too short for everything. The
            // buttons always stay, the picture gives way, the text can scroll.
            ViewThatFits(in: .vertical) {
                VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                    picture
                    words
                }
                ScrollView { words }
                    .scrollBounceBehavior(.basedOnSize)
            }
            .frame(maxHeight: .infinity, alignment: .topLeading)
            HangsPrimaryButton(title: "Continue", action: onContinue)
                .accessibilityIdentifier("voiceExplanation.continue")
            HangsGhostButton(title: "Not now", color: Theme.Hangs.Colors.muted, action: onNotNow)
                .frame(maxWidth: .infinity, minHeight: 44)
                .accessibilityIdentifier("voiceExplanation.notNow")
        }
        .padding(Theme.Hangs.Spacing.md)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .presentationDetents([.medium, .large])
        // A container of its own, so the id does not cover the children's ids.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("voiceExplanation.root")
    }

    private var picture: some View {
        Image("setup-voice")
            .resizable()
            .scaledToFit()
            .frame(height: 96)
            .accessibilityHidden(true)
    }

    private var words: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            Text("Play by voice")
                .font(.hangsTitle)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .accessibilityAddTraits(.isHeader)
            Text("Trubbo needs the microphone to hear your answers and speech recognition to understand commands.")
                .font(.hangsBody)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("voiceExplanation.note")
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
