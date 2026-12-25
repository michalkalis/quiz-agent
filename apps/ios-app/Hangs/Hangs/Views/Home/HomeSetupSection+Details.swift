//
//  HomeSetupSection+Details.swift
//  Hangs
//
//  #257.3: the rest of the Home setup rows. With kids the category row is the
//  age and the topic (the menus the "Kvíz | S deťmi" Home had since #236);
//  under the card the low-key "All quiz settings" opens in place with what the
//  closed "How you play" sheet held: number of questions, language and when to
//  show the answers.
//

import SwiftUI

extension HomeSetupSection {
    // MARK: With kids

    /// #236: "Age" replaces "Difficulty" (canvas F3).
    var bandMenu: some View {
        Menu {
            ForEach(viewModel.familyBands, id: \.self) { band in
                Button {
                    viewModel.selectFamilyBand(band)
                } label: {
                    if viewModel.familySettings.band == band {
                        Label(band.label, systemImage: "checkmark")
                    } else {
                        Text(verbatim: band.label)
                    }
                }
                .accessibilityLabel(Text(band.spokenLabel))
                .accessibilityIdentifier("home.band.\(band.rawValue)")
            }
        } label: {
            HangsConfigRowLabel(label: "Age", value: viewModel.familySettings.band?.label ?? "")
        }
        .accessibilityValue(viewModel.familySettings.band.map { Text($0.spokenLabel) } ?? Text(verbatim: ""))
        .accessibilityIdentifier("home.band.menu")
    }

    /// #236: the topic of the round.
    var topicMenu: some View {
        Menu {
            ForEach(viewModel.familyBandTopics) { topic in
                Button {
                    viewModel.selectFamilyTopic(topic.key)
                } label: {
                    if viewModel.familyTopic == topic {
                        Label(topic.name, systemImage: "checkmark")
                    } else {
                        Text(verbatim: topic.name)
                    }
                }
                .accessibilityIdentifier("home.topic.\(topic.key)")
            }
        } label: {
            HangsConfigRowLabel(label: "Topic", value: viewModel.familyTopic?.name ?? "")
        }
        .accessibilityIdentifier("home.topic.menu")
    }

    // MARK: All quiz settings

    var allSettings: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            Button {
                if !showsAllSettings { viewModel.playSettingsOpened() }
                showsAllSettings.toggle()
            } label: {
                HStack(spacing: Theme.Hangs.Spacing.xxs) {
                    Text("All quiz settings")
                    Image(systemName: "chevron.down")
                        .rotationEffect(.degrees(showsAllSettings ? 180 : 0))
                }
                .font(.hangsCaption.weight(.semibold))
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .frame(maxWidth: .infinity, minHeight: 36)
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("home.allSettings")
            if showsAllSettings {
                HangsCard {
                    VStack(spacing: 0) {
                        if viewModel.homeShowsClassicRows {
                            questionCountMenu
                            divider
                        }
                        languageMenu
                        divider
                        answerRevealMenu
                    }
                }
                .transition(reduceMotion ? .identity : .opacity.combined(with: .move(edge: .top)))
            }
        }
    }

    private var questionCountMenu: some View {
        Menu {
            ForEach(QuizSettings.questionCountOptions, id: \.self) { count in
                Button {
                    viewModel.setQuestionCount(count)
                } label: {
                    if viewModel.settings.numberOfQuestions == count {
                        Label(String(count), systemImage: "checkmark")
                    } else {
                        Text(verbatim: String(count))
                    }
                }
                .accessibilityIdentifier("home.questions.\(count)")
            }
        } label: {
            HangsConfigRowLabel(label: "Number of questions", value: String(viewModel.settings.numberOfQuestions))
        }
        .accessibilityIdentifier("home.questions.menu")
    }

    // #82 item 4 (decision 7): every picker marks the active choice with a checkmark.
    private var languageMenu: some View {
        Menu {
            ForEach(Language.selectableLanguages) { option in
                Button {
                    viewModel.chooseLanguage(option.id)
                } label: {
                    if viewModel.settings.language == option.id {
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
            HangsConfigRowLabel(label: "Language", value: Language.selectable(viewModel.settings.language).nativeName)
        }
        .accessibilityIdentifier("home-language-menu")
    }

    private var answerRevealMenu: some View {
        Menu {
            ForEach(AnswerRevealMode.allCases) { mode in
                Button {
                    viewModel.settings.answerRevealMode = mode
                } label: {
                    if viewModel.settings.answerRevealMode == mode {
                        Label(mode.displayName, systemImage: "checkmark")
                    } else {
                        Text(mode.displayName)
                    }
                }
                .accessibilityIdentifier("home.answerReveal.\(mode.rawValue)")
            }
        } label: {
            HangsConfigRowLabel(label: "When to show answers", value: viewModel.settings.answerRevealMode.displayName)
        }
        .accessibilityIdentifier("home-answer-reveal-menu")
    }
}
