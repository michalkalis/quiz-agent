//
//  HomePlayStyleSheet.swift
//  Hangs
//
//  #253 (founder 2026-11-29/30, 2026-12-01): the sheet behind the Home "How
//  you play" card, laid out like the lobby's "Game rules" sheet. Language and
//  difficulty (moved here from Home, same menus), who's playing (only while
//  family mode is offered), game mode, sound mode and the number of
//  questions, with the start setup's words. A round with kids is set by its
//  age and topic, so it keeps the language, who plays and the sound only.
//  2026-12-02: last, the switch for the start setup coming by itself.
//

import SwiftUI

struct HomePlayStyleSheet: View {
    @Environment(\.dismiss) private var dismiss

    /// The quiz language's id.
    let language: String
    let onChooseLanguage: (String) -> Void
    @Binding var difficulty: String
    /// Nil hides the row: family mode is not offered.
    let withKids: Binding<Bool>?
    @Binding var quickGame: Bool
    @Binding var silentMode: Bool
    @Binding var questionCount: Int
    /// Nil hides the switch (previews, snapshots without a gate).
    var startSetup: StartSetupGate?

    private var playsWithKids: Bool { withKids?.wrappedValue == true }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
                header
                HangsCard {
                    VStack(spacing: 0) {
                        languageMenu
                        if !playsWithKids {
                            HangsDivider()
                                .padding(.leading, Theme.Hangs.Spacing.md)
                            difficultyMenu
                        }
                    }
                }
                if let withKids {
                    choice("Who's playing", selection: withKids, identifier: "home.playStyle.who") {
                        Text("Classic game").tag(false)
                        Text("With kids").tag(true)
                    }
                }
                if !playsWithKids {
                    choice("Game mode", selection: $quickGame, identifier: "home.playStyle.pace") {
                        Text("Timed").tag(true)
                        Text("Relaxed").tag(false)
                    }
                }
                choice("Audio mode", selection: $silentMode, identifier: "home.playStyle.sound") {
                    Text("Audio mode: on").tag(false)
                    Text("Audio mode: off").tag(true)
                }
                if !playsWithKids {
                    choice("Number of questions", selection: $questionCount, identifier: "home.playStyle.questions") {
                        ForEach(QuizSettings.questionCountOptions, id: \.self) { count in
                            Text(verbatim: String(count)).tag(count)
                        }
                    }
                }
                if let startSetup {
                    HomeStartSetupSwitch(gate: startSetup)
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

    // #82 item 4 (decision 7): every picker marks the active choice with a checkmark.
    private var languageMenu: some View {
        Menu {
            ForEach(Language.selectableLanguages) { option in
                Button {
                    onChooseLanguage(option.id)
                } label: {
                    if language == option.id {
                        Label(option.nativeName, systemImage: "checkmark")
                    } else {
                        Text(option.nativeName)
                    }
                }
                .accessibilityIdentifier("home.language.\(option.id)")
            }
        } label: {
            // #252 (founder 2026-11-27): plain "Language" here; Settings
            // keeps "Quiz language" beside the app language (#130).
            HangsConfigRowLabel(label: "Language", value: Language.selectable(language).nativeName)
        }
        .accessibilityIdentifier("home-language-menu")
    }

    private var difficultyMenu: some View {
        Menu {
            ForEach(Config.difficultyOptions, id: \.0) { id, display in
                Button {
                    difficulty = id
                } label: {
                    if difficulty == id {
                        Label(display, systemImage: "checkmark")
                    } else {
                        Text(display)
                    }
                }
                .accessibilityIdentifier("home.difficulty.\(id)")
            }
        } label: {
            HangsConfigRowLabel(
                label: "Difficulty",
                value: Config.difficultyOptions.first { $0.0 == difficulty }?.1 ?? difficulty
            )
        }
        .accessibilityIdentifier("home-difficulty-menu")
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
