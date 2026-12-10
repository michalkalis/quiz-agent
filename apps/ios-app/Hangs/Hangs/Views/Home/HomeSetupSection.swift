//
//  HomeSetupSection.swift
//  Hangs
//
//  #257.3 (founder 2026-12-08, live design variant A): Home is the game
//  setup screen. Two tiles (Voice, Timed), then one card of rows: the quiet
//  "With kids" switch, Category (with kids: Age and Topic), Difficulty (a
//  classic game only), "Time per question" (slides in while Timed is on) and
//  "Volume" (slides in while Voice is on); under it the low-key "All game
//  settings" opens in place. Every change animates what it changes and taps
//  a haptic; Reduce Motion swaps the animation for the plain change.
//

import SwiftUI

struct HomeSetupSection<AboveCard: View>: View {
    @ObservedObject var viewModel: QuizViewModel
    /// The player has touched a tile once: the attention animation stays off.
    @Binding var tilesTouched: Bool
    let openCategories: () -> Void
    /// What sits between the tiles and the settings card (the daily challenge).
    private let aboveCard: AboveCard

    /// #257.4: the permission flow behind the Voice tile.
    @ObservedObject var voicePermission: HomeVoicePermission

    @Environment(\.accessibilityReduceMotion) var reduceMotion
    @Environment(\.openURL) var openURL
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State var showsAllSettings: Bool

    /// `startsExpanded`: "All quiz settings" opens with the screen (tests and previews).
    init(
        viewModel: QuizViewModel,
        tilesTouched: Binding<Bool>,
        openCategories: @escaping () -> Void,
        startsExpanded: Bool = false,
        @ViewBuilder aboveCard: () -> AboveCard
    ) {
        self.aboveCard = aboveCard()
        self.viewModel = viewModel
        _voicePermission = ObservedObject(wrappedValue: viewModel.homeVoicePermission)
        _tilesTouched = tilesTouched
        self.openCategories = openCategories
        _showsAllSettings = State(initialValue: startsExpanded)
    }

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            tiles
            voiceNotice
            aboveCard
            HangsCard {
                VStack(spacing: 0) {
                    if viewModel.isFamilyModeAvailable {
                        kidsRow
                        divider
                    }
                    categoryRows
                    if viewModel.homeShowsClassicRows {
                        VStack(spacing: 0) { divider; difficultyRow }.transition(slide)
                    }
                    if viewModel.homeShowsTimeRow {
                        VStack(spacing: 0) { divider; timeRow }.transition(slide)
                    }
                    if viewModel.homeShowsVolumeRow {
                        VStack(spacing: 0) { divider; volumeRow }.transition(slide)
                    }
                }
                .clipped()
            }
            allSettings
        }
        .animation(motion, value: viewModel.homeShowsTimeRow)
        .animation(motion, value: viewModel.homeShowsVolumeRow)
        .animation(motion, value: viewModel.homeShowsClassicRows)
        .animation(motion, value: showsAllSettings)
        .animation(motion, value: voicePermission.notice)
        .sheet(isPresented: Binding(
            get: { voicePermission.isExplaining },
            set: { if !$0 { voicePermission.declineExplanation() } }
        )) {
            VoiceExplanationSheet(
                onContinue: voicePermission.confirmExplanation,
                onNotNow: voicePermission.declineExplanation
            )
        }
    }

    // MARK: Animation

    var motion: Animation? { reduceMotion ? nil : .snappy(duration: 0.4) }

    private var slide: AnyTransition {
        reduceMotion ? .identity : .move(edge: .top).combined(with: .opacity)
    }

    func change(_ apply: () -> Void) {
        withAnimation(motion, apply)
    }

    // MARK: Tiles

    @ViewBuilder
    private var tiles: some View {
        let pair = Group {
            HomeSetupTile(
                imageName: "setup-voice",
                title: "Voice",
                status: viewModel.isHomeVoiceOn ? "Listens for commands" : "You play by tapping",
                isOn: viewModel.isHomeVoiceOn,
                attention: !tilesTouched
            ) { toggleVoice() }
                .accessibilityIdentifier("home.tile.voice")
            HomeSetupTile(
                imageName: "setup-timed",
                title: "Timed",
                status: timedStatus,
                isOn: viewModel.settings.quickGame,
                attention: !tilesTouched,
                attentionDelay: 0.5
            ) { toggleTimed() }
                .accessibilityIdentifier("home.tile.timed")
        }
        if dynamicTypeSize.isAccessibilitySize {
            VStack(spacing: Theme.Hangs.Spacing.sm) { pair }
        } else {
            HStack(spacing: Theme.Hangs.Spacing.sm) { pair }
        }
    }

    private var timedStatus: LocalizedStringKey {
        if viewModel.homeTimedIsSilentShort { return "Short time per question" }
        guard let seconds = viewModel.homeTimeSeconds else { return "No countdown" }
        return "\(seconds) s per question"
    }

    private func toggleTimed() {
        tilesTouched = true
        viewModel.homeTileTouched()
        change { viewModel.setHomeTimed(!viewModel.settings.quickGame) }
    }

    // MARK: Rows

    var divider: some View {
        HangsDivider().padding(.leading, Theme.Hangs.Spacing.md)
    }

    /// The quiet switch: "With kids", with its picture, above the category row.
    private var kidsRow: some View {
        Toggle(isOn: Binding(
            get: { viewModel.isFamilyModeOn },
            set: { on in change { viewModel.setFamilyMode(on) } }
        )) {
            HStack(spacing: Theme.Hangs.Spacing.xs) {
                Image("setup-kids")
                    .resizable()
                    .scaledToFit()
                    .frame(height: 30)
                    .accessibilityHidden(true)
                Text("With kids")
                    .font(HangsRowStyle.labelFont)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
            }
        }
        .tint(Theme.Hangs.Colors.liveAccent)
        .padding(HangsRowStyle.padding)
        .frame(minHeight: HangsRowStyle.minHeight)
        .sensoryFeedback(.selection, trigger: viewModel.isFamilyModeOn)
        .accessibilityIdentifier("home.kids")
    }

    @ViewBuilder
    private var categoryRows: some View {
        if viewModel.isFamilyModeOn {
            bandMenu
            divider
            topicMenu
        } else {
            HangsConfigRow(label: "Category", value: viewModel.settings.homeCategoryValue(extras: viewModel.extraCatalog)) {
                viewModel.categoryPickerOpened(from: .pill)
                openCategories()
            }
            .accessibilityIdentifier("home-categories-menu")
        }
    }

    private var difficultyRow: some View {
        segmentedRow(
            label: "Difficulty",
            selection: Binding(get: { viewModel.settings.difficulty }, set: { viewModel.settings.difficulty = $0 }),
            options: Config.difficultyOptions.map { ($0.0, $0.1) },
            identifier: "home.difficulty"
        )
    }

    private var timeRow: some View {
        segmentedRow(
            label: "Time per question",
            selection: Binding(get: { viewModel.timedThinkingSeconds }, set: { viewModel.settings.thinkingTime = $0 }),
            options: QuizViewModel.homeTimeOptions.map { ($0, Self.secondsDisplay($0)) },
            identifier: "home.time"
        )
    }

    private var volumeRow: some View {
        HStack(spacing: Theme.Hangs.Spacing.sm) {
            Text("Volume")
                .font(HangsRowStyle.labelFont)
                .foregroundStyle(Theme.Hangs.Colors.ink)
            SystemVolumeSlider()
                .frame(height: 34)
                .frame(maxWidth: .infinity)
                .accessibilityLabel(Text("Volume"))
                .accessibilityIdentifier("home.volume")
        }
        .padding(HangsRowStyle.padding)
        .frame(minHeight: HangsRowStyle.minHeight)
        .accessibilityElement(children: .contain)
    }

    /// A label with a segmented choice: side by side, or stacked when it does not fit.
    private func segmentedRow<Value: Hashable>(
        label: LocalizedStringKey,
        selection: Binding<Value>,
        options: [(Value, String)],
        identifier: String
    ) -> some View {
        let title = Text(label).font(HangsRowStyle.labelFont).foregroundStyle(Theme.Hangs.Colors.ink)
        let picker = Picker(selection: selection) {
            ForEach(options, id: \.0) { value, text in Text(verbatim: text).tag(value) }
        } label: { Text(label) }
            .pickerStyle(.segmented)
            .accessibilityIdentifier(identifier)
        return ViewThatFits(in: .horizontal) {
            HStack(spacing: Theme.Hangs.Spacing.sm) {
                title
                Spacer(minLength: 0)
                picker.fixedSize()
            }
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xs) {
                title
                picker
            }
        }
        .padding(HangsRowStyle.padding)
        .frame(minHeight: HangsRowStyle.minHeight)
        .sensoryFeedback(.selection, trigger: selection.wrappedValue)
    }

    static func secondsDisplay(_ seconds: Int) -> String {
        String(localized: "\(seconds)s", bundle: .interface, locale: .interface, comment: "Seconds value in session settings, e.g. 10s")
    }
}

extension HomeSetupSection where AboveCard == EmptyView {
    init(viewModel: QuizViewModel, tilesTouched: Binding<Bool>, openCategories: @escaping () -> Void, startsExpanded: Bool = false) {
        self.init(
            viewModel: viewModel, tilesTouched: tilesTouched, openCategories: openCategories,
            startsExpanded: startsExpanded, aboveCard: { EmptyView() }
        )
    }
}
