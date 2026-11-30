//
//  HomePlayStyleSheet.swift
//  Hangs
//
//  #253 (founder 2026-11-29/30): the sheet behind the Home "How you play"
//  card, laid out like the lobby's "Game rules" sheet. Who's playing (only
//  while family mode is offered), game mode, sound mode and the number of
//  questions, with the start setup's words. A round with kids is set by its
//  topic, so it keeps who plays and the sound only.
//

import SwiftUI

struct HomePlayStyleSheet: View {
    @Environment(\.dismiss) private var dismiss

    /// Nil hides the row: family mode is not offered.
    let withKids: Binding<Bool>?
    @Binding var quickGame: Bool
    @Binding var silentMode: Bool
    @Binding var questionCount: Int

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                header
                if let withKids {
                    choice("Who's playing", selection: withKids, identifier: "home.playStyle.who") {
                        Text("This phone").tag(false)
                        Text("With kids").tag(true)
                    }
                }
                if withKids?.wrappedValue != true {
                    choice("Game mode", selection: $quickGame, identifier: "home.playStyle.pace") {
                        Text("Fast").tag(true)
                        Text("With explanations").tag(false)
                    }
                }
                choice("Sound mode", selection: $silentMode, identifier: "home.playStyle.sound") {
                    Text("By voice").tag(false)
                    Text("Quietly").tag(true)
                }
                if withKids?.wrappedValue != true {
                    choice("Number of questions", selection: $questionCount, identifier: "home.playStyle.questions") {
                        ForEach(QuizSettings.questionCountOptions, id: \.self) { count in
                            Text(verbatim: String(count)).tag(count)
                        }
                    }
                }
            }
            .padding(Theme.Hangs.Spacing.md)
        }
        .scrollBounceBehavior(.basedOnSize)
        .background(Theme.Hangs.Colors.bgSheet.ignoresSafeArea())
        .presentationDetents([.medium, .large])
        .accessibilityIdentifier("home.playStyle.sheet")
    }

    private var header: some View {
        HStack {
            Text("How you play")
                .font(.hangsHeading)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .frame(maxWidth: .infinity, alignment: .leading)
                .accessibilityAddTraits(.isHeader)
            Button("Done") { dismiss() }
                .font(.hangsButton)
                .foregroundStyle(Theme.Hangs.Colors.ink)
                .accessibilityIdentifier("home.playStyle.done")
        }
    }

    private func choice<Value: Hashable>(
        _ label: LocalizedStringKey,
        selection: Binding<Value>,
        identifier: String,
        @ViewBuilder options: () -> some View
    ) -> some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
            HangsSectionLabel(text: label)
            Picker(label, selection: selection, content: options)
                .pickerStyle(.segmented)
                .accessibilityIdentifier(identifier)
        }
    }
}
