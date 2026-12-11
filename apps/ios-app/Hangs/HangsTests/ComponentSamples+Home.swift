//
//  ComponentSamples+Home.swift
//  HangsTests
//
//  The Home game-setup pieces (#257) and the shared chrome pieces that were
//  missing from the catalog: brand mark, category chip, segmented progress.
//  Not sampled: `HomeNearbyNotice` and `HomeStartRow` (they need a live
//  `TogetherEntry` / room model), `HomePackRow` (an order snapshot).
//

@testable import Hangs
import SwiftUI

nonisolated extension ComponentSample {
    static var homeSetup: [ComponentSample] { tiles + timedSilent + homeButtons + chrome }

    /// A tile is half the screen wide on Home.
    private static let tileWidth: CGFloat = 170

    private static var tiles: [ComponentSample] {
        [
            ComponentSample("setupTile.voiceOn") {
                HomeSetupTile(imageName: "setup-voice", title: "Voice", status: "Listens for commands", isOn: true) {}
                    .frame(width: tileWidth)
            },
            ComponentSample("setupTile.voiceOff") {
                HomeSetupTile(imageName: "setup-voice", title: "Voice", status: "You play by tapping", isOn: false) {}
                    .frame(width: tileWidth)
            },
            ComponentSample("setupTile.timedOn") {
                HomeSetupTile(imageName: "setup-timed", title: "Timed", status: "30 seconds to answer", isOn: true) {}
                    .frame(width: tileWidth)
            },
            ComponentSample("setupTile.timedOff") {
                HomeSetupTile(imageName: "setup-timed", title: "Timed", status: "Take your time", isOn: false) {}
                    .frame(width: tileWidth)
            },
        ]
    }

    /// Founder 2026-12-10: Voice off + Timed on still shows the time row.
    private static var timedSilent: [ComponentSample] {
        [
            ComponentSample("homeSetup.timedSilent") {
                let vm = Fixtures.makeViewModel()
                vm.settings.silentMode = true
                vm.settings.quickGame = true
                return HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {})
                    .padding(Theme.Hangs.Spacing.md)
                    .frame(width: 390)
            },
        ]
    }

    private static var homeButtons: [ComponentSample] {
        [
            ComponentSample("multiplayerButton.default") {
                HomeMultiplayerButton {}.frame(maxWidth: .infinity, alignment: .leading)
            },
            ComponentSample("multiplayerButton.fullWidth") { HomeMultiplayerButton(fillsWidth: true) {} },
            ComponentSample("aiDisclosure.default") { HomeAIDisclosure() },
            ComponentSample("extraBadge.withEnd") {
                ExtraCategoryBadge(category: ExtraCategory(key: "extra-christmas", name: "Christmas", until: "2026-12-31"))
                    .foregroundStyle(Theme.Hangs.Colors.ink)
            },
            ComponentSample("extraBadge.noEnd") {
                ExtraCategoryBadge(category: ExtraCategory(key: "extra-cinema", name: "In cinemas", until: nil))
                    .foregroundStyle(Theme.Hangs.Colors.ink)
            },
        ]
    }

    private static var chrome: [ComponentSample] {
        [
            ComponentSample("brandMark.default") { HangsBrandMark() },
            ComponentSample("categoryChip.default") {
                HangsCategoryChip(name: "Geography")
                    .foregroundStyle(Theme.Hangs.Category.style(for: "geography-world").text)
                    .padding(Theme.Hangs.Spacing.sm)
                    .background(Theme.Hangs.Category.style(for: "geography-world").fill)
            },
            ComponentSample("categoryChip.longName") {
                HangsCategoryChip(name: "Food and everyday life, cooking and kitchens")
                    .foregroundStyle(Theme.Hangs.Category.style(for: "sports").text)
                    .padding(Theme.Hangs.Spacing.sm)
                    .background(Theme.Hangs.Category.style(for: "sports").fill)
            },
            ComponentSample("segmentedProgress.start") { HangsSegmentedProgress(current: 1, total: 10) },
            ComponentSample("segmentedProgress.middle") { HangsSegmentedProgress(current: 6, total: 10) },
            ComponentSample("segmentedProgress.recording") {
                HangsSegmentedProgress(current: 6, total: 10, tint: Theme.Hangs.VoiceOrb.pink[0])
            },
        ]
    }
}
