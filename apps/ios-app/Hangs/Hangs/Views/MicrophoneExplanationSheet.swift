//
//  MicrophoneExplanationSheet.swift
//  Hangs
//
//  #253 (founder 2026-12-03): a voice quiz started while iOS never asked for
//  the microphone (the setup was skipped or answered "Audio mode: off")
//  first explains why, with the setup's own words; iOS asks only after
//  "Allow Microphone".
//

import SwiftUI

struct MicrophoneExplanationSheet: View {
    let onAllow: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            Text("Microphone")
                .font(.hangsTitle)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .accessibilityAddTraits(.isHeader)
            Text("Trubbo needs microphone access to hear your answers. You can also type them.")
                .font(.hangsBody)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("micExplanation.note")
            Spacer(minLength: 0)
            HangsPrimaryButton(title: "Allow Microphone", action: onAllow)
                .accessibilityIdentifier("micExplanation.allow")
        }
        .padding(Theme.Hangs.Spacing.md)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .presentationDetents([.medium])
        // A container of its own, so the id does not cover the children's ids.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("micExplanation.root")
    }
}
