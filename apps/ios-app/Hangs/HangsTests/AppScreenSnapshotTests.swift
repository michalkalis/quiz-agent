//
//  AppScreenSnapshotTests.swift
//  HangsTests
//
//  #194 phase A2: pixel + text-contract coverage for the screens the hero suite
//  does not freeze — Settings, the start setup (#253, the onboarding since), Completion (with and
//  without the upsell card), the set recap, the answer confirmation sheet, the
//  order-pack flow, the contextual sign-in sheet and the error screen. The
//  redesign (#194, "Sklo nad kartami") restyles every one of them; a baseline
//  here is what lets each redesign PR show a before/after and catch a layout
//  change nobody meant.
//
//  Same machinery and rules as `HeroScreenSnapshotTests` (read its header):
//  the text contract gates every CI run, pixels (1x, dark, default + accessibility
//  Dynamic Type, sk/cs/en) run only on `SnapshotBaseline.iosVersion`, host
//  appearance / text size / locale are pinned on the view, and a diff is
//  re-recorded on purpose after a human looked at it — never to turn a run green.
//
//  Baselines live in `__Snapshots__/AppScreenSnapshotTests/`.
//  The screen builders are in `AppScreen+Quiz.swift` and `AppScreen+Flows.swift`.
//

import Foundation
@testable import Hangs
import SnapshotTesting
import SwiftUI
import Testing
import UIKit
import ViewInspector

/// The screens, each in one fixed, settled state. Raw values are baseline file
/// names — keep them stable.
@MainActor
enum AppScreen: String, CaseIterable {
    case settings
    case completion, completionUpsell
    case setRecap
    case confirmTranscribing, confirmTranscript
    /// #257: the no-answer sheet with all three spoken words live (mic + quotes), the width case.
    case confirmNoAnswer
    case orderForm, orderSummary, orderPreparing, orderReadyGenerating, orderReady, orderFailed
    /// #240: the wait for a custom pack ran out while the pack is still being made.
    case orderStillPreparing
    case signInIdle, signInSigningIn, signInFailed, signInCredit, signInPack
    case errorRetry, errorGoHome, errorDismiss
    case paywallPack, paywallAllowanceSpent, paywallOffline
    // #256: the offer and the sign-in prompt on the voice-only limit.
    case paywallVoiceOnly, signInVoiceCredit
    case homeCredits, homeSubscriber, homeGrace, homeExpired, homePacks, homePacksLongTitle, homeCategories
    case myPacks, myPacksLoadFailed
    /// #254.15: My packs with no packs yet and signed out, each with its house drawing.
    case myPacksEmpty, myPacksSignIn
    case dailyEndGood, dailyEndWeak, homeDaily, homeDailyPlayed
    /// #205.8: the card promising the extra questions, and after finishing with them left.
    case homeDailyOffer, homeDailyPlayedBonus
    case roomLobbyHost, roomLobbyGuest, roomQuestion, roomQuestionHost, roomReveal, roomRevealTyped, roomRevealPaused, roomFinal, roomFinalExpanded, roomRules, roomRulesLobby, roomLobbyHostFull
    /// #240.9: reading and grading in progress, a cancelled question, a guest at the end, the ranking picture.
    case roomQuestionReading, roomQuestionGrading, roomRevealCancelled, roomFinalGuest, roomRankingShareImage
    /// #249.4: a question the host paused, on a guest's and on the host's phone.
    case roomQuestionPaused, roomQuestionPausedHost
    /// #249.5: a typed-answer question with solo's Answer and Type (guest, host) and the open mic.
    case roomQuestionTyped, roomQuestionTypedHost, roomQuestionRecording
    /// #256.6b: the game waits for the next question of a pack still being made (a guest's phone).
    case roomAwaitingQuestion
    /// #257.9: kids topics in a game together: the picker's second screen, the host's lobby, the end without a ranking.
    case roomKidsPicker, roomLobbyHostKids, roomFinalKids
    case profile, profileNewPlayer, profileLoadFailed, allStats
    case recapShareImage
    /// #232: share a quiz by link (1A send card, 4A ranking, 3 paste row, 5A picker).
    case completionShare, sharedQuizRanking, homeSharedPaste, roomContentPicker
    /// #236: Home in the family mode „S deťmi“ per age band, and the age sheet.
    case homeFamily46, homeFamily79, homeFamily1012, familyBandSheet
    /// "No sound" (founder 2026-11-22): Home with the switch on, a silent question.
    case homeSilent, questionSilent, questionSilentMCQ
    /// #257.8: Home with Multiplayer beside Start and the "a game is nearby" notice.
    case homeMultiplayer
    /// #253 (2026-12-03): the explanation before a voice quiz's first question,
    /// and #257.4 the one before the permissions when Voice is turned on at Home.
    case microphoneExplanation, voiceExplanation
    /// #255: the question report sheet empty and with two reasons and a
    /// note, and the thank-you over the question after Send.
    case questionReportSheet, questionReportSheetFilled, questionReportThanks
    /// #255.5: the wrong-answer result with the thank-you and "Give me the
    /// point", and the same result after the player took the point.
    case resultAcceptOffer, resultAccepted
    /// #267: a sound question (open, with options), its result with the clip's
    /// credit, and both with a clip that could not be loaded.
    case questionSound, questionSoundMCQ, questionSoundFailed, questionSoundReplaced, resultSound, resultSoundFailed
    /// #267: the list of sound authors behind the Settings row, and without an answer or an author.
    case soundCredits, soundCreditsFailed, soundCreditsEmpty

    /// Settings is a long scroll view; a device-height frame would freeze only its
    /// first screenful, so it renders on a tall canvas instead — tall enough for
    /// Voice through Custom packs in every language, and cut above About's Version
    /// row, which changes with every release bump.
    var height: CGFloat {
        self == .settings ? 1820 : SnapshotBaseline.height
    }
}

// MARK: - Determinism

// MARK: - Text contract

/// Every rendered Text (resolved for `language`) and every accessibility
/// identifier, in tree order — see `HeroScreenSnapshotTests` for why.
@MainActor
private func buildTextContract(of screen: AppScreen, in language: HeroLanguage) async throws -> String {
    let view = await screen.make()
    let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String

    var lines = ["# texts"]
    try await ViewHosting.host(view, function: "\(screen.rawValue)-\(language.rawValue)") {
        let tree = try view.inspect()
        for text in tree.findAll(ViewType.Text.self) {
            guard let value = try? text.string(locale: language.locale) else { continue }
            // The app version changes with every release bump; it is not layout.
            if value == version { continue }
            // Settings: the voice-diagnostics group and everything below it is
            // built from the host's audio route and file system (and the Debug-only
            // developer group), so it is not part of the stable, shipped screen.
            // The sentinel is the English source key, so test it in English — the
            // label is translated in sk/cs.
            if screen == .settings,
               (try? text.string(locale: HeroLanguage.en.locale)) == "voice diagnostics" { break }
            lines.append(value)
        }
        lines.append("# identifiers")
        for node in tree.findAll(where: { (try? $0.accessibilityIdentifier()) != nil }) {
            if let id = try? node.accessibilityIdentifier() {
                if screen == .settings, id == "settings-voice-processing-toggle" { break }
                lines.append(id)
            }
        }
    }
    return lines.joined(separator: "\n")
}

@Suite("App screen snapshots")
@MainActor
struct AppScreenSnapshotTests {
    @Test("text contract", arguments: AppScreen.allCases, HeroLanguage.allCases)
    func textContract(screen: AppScreen, language: HeroLanguage) async throws {
        // Code-made text speaks English whatever the simulator speaks (#264.3).
        await HeroLanguage.en.enterInterfaceFace()
        defer { HeroLanguage.leaveInterfaceFace() }
        let contract = try await buildTextContract(of: screen, in: language)
        assertSnapshot(of: contract, as: .lines, named: "\(screen.rawValue)-\(language.rawValue)")
    }

    @Test(
        "pixels",
        .enabled(if: SnapshotBaseline.runtimeMatches, "pixel baselines were recorded on iOS \(SnapshotBaseline.iosVersion); re-record on this runtime to enable them here"),
        arguments: AppScreen.pixelScreens, HeroLanguage.allCases
    )
    func pixels(screen: AppScreen, language: HeroLanguage) async {
        await language.enterInterfaceFace()
        defer { HeroLanguage.leaveInterfaceFace() }
        // Pinned, not inherited — same as the hero suite (dark, 1x, fixed locale).
        let view = await screen.make()
            .environment(\.hangsCardMotion, false)
            .environment(\.locale, language.locale)
            .environment(\.layoutDirection, .leftToRight)
            .environment(\.colorScheme, .dark)
            .preferredColorScheme(.dark)
        let strategy: Snapshotting<AnyView, UIImage> = .image(
            precision: 0.9995,
            perceptualPrecision: 0.98,
            layout: .fixed(width: SnapshotBaseline.width, height: screen.height),
            traits: UITraitCollection(traitsFrom: [
                UITraitCollection(displayScale: 1),
                UITraitCollection(userInterfaceStyle: .dark),
                UITraitCollection(preferredContentSizeCategory: .large),
            ])
        )
        assertSnapshot(
            of: AnyView(view.dynamicTypeSize(.large)),
            as: strategy,
            named: "\(screen.rawValue)-\(language.rawValue)"
        )
        assertSnapshot(
            of: AnyView(view.dynamicTypeSize(.accessibility2)),
            as: strategy,
            named: "\(screen.rawValue)-\(language.rawValue)-xl"
        )
        // #194 B: the redesign is light-first, so the default size is frozen in
        // light too (the dark pair above stays; layout does not depend on it).
        let light = await screen.make()
            .environment(\.hangsCardMotion, false)
            .environment(\.locale, language.locale)
            .environment(\.layoutDirection, .leftToRight)
            .environment(\.colorScheme, .light)
            .preferredColorScheme(.light)
        assertSnapshot(
            of: AnyView(light.dynamicTypeSize(.large)),
            as: .image(
                precision: 0.9995,
                perceptualPrecision: 0.98,
                layout: .fixed(width: SnapshotBaseline.width, height: screen.height),
                traits: UITraitCollection(traitsFrom: [
                    UITraitCollection(displayScale: 1),
                    UITraitCollection(userInterfaceStyle: .light),
                    UITraitCollection(preferredContentSizeCategory: .large),
                ])
            ),
            named: "\(screen.rawValue)-\(language.rawValue)-light"
        )
    }
}
