//
//  VoiceOnlyTextsTests.swift
//  HangsTests
//
//  #256 voice-only limit, task 256.5d (founder 2026-12-03/04): on the new
//  model only spoken answers are counted, so the offer, the pack, the daily
//  reward and the game together speak in voice answers, and the question
//  limit states (shorter set, upsell, game ended early) never show. With
//  `voice_only` false or absent every screen must stay exactly as today,
//  because released builds and a server with the switch off keep the
//  question limit. Each place is pinned in both switch positions.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

private nonisolated func usage(voiceOnly: Bool, remaining: Int = 3) -> UsageInfo {
    var usage = UsageInfo(
        userId: "test-subject", isPremium: false, questionsUsed: 147, questionsLimit: 150, remaining: remaining,
        resetsAt: "2099-01-01T00:00:00+00:00", subscriptionStatus: "none", creditBalance: 0
    )
    if voiceOnly {
        usage.voiceOnly = true
        usage.monthlyVoiceLimit = 100
        usage.monthlyVoiceUsed = 13
        usage.monthlyVoiceRemaining = 87
    }
    return usage
}

@MainActor
private func texts(_ tree: InspectableView<ViewType.ClassifiedView>) -> [String] {
    tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
}

/// The string the catalog gives `key` in `language`, digits on plain spaces.
private func localized(_ language: String, _ value: (Bundle, Locale) -> String) throws -> String {
    let path = try #require(Bundle.main.path(forResource: language, ofType: "lproj"))
    let bundle = try #require(Bundle(path: path))
    return value(bundle, Locale(identifier: language))
        .replacingOccurrences(of: "\u{202F}", with: " ")
        .replacingOccurrences(of: "\u{00A0}", with: " ")
}

// MARK: - Paywall and the pack

@MainActor
@Suite("Voice-only texts: paywall and Voice pack (#256)")
struct VoiceOnlyPaywallTextTests {
    private func store() async -> StoreManager {
        let purchases = MockPurchaseService()
        purchases.stubbedIsEntitled = false
        purchases.stubbedOfferings = PurchasableOfferings(
            monthly: PurchasableProduct(id: StoreProduct.monthlySubId, displayPrice: "€4.99", displayName: "Trubbo Plus"),
            pack: PurchasableProduct(id: StoreProduct.packId, displayPrice: "€1.99", displayName: "Voice pack 100")
        )
        let store = StoreManager(purchaseService: purchases)
        await store.loadOfferings()
        return store
    }

    // WHY: a player on the voice-only limit buys voice answers; an offer that
    // still sells "questions" promises something the server no longer counts.
    @Test("voice-only: Plus, the pack and the buy button speak in voice answers, and tapping and typing are unlimited")
    func voiceOnlyOffer() async throws {
        let view = await PaywallView(storeManager: store(), limitError: nil, voiceOnly: true, onDismiss: {}, initialPlan: .pack)
        try await ViewHosting.host(view) {
            let all = try texts(view.inspect())
            #expect(all.contains("1,000 voice answers a month"), "\(all)")
            #expect(all.contains { $0.contains("1,000 voice answers a month for") && $0.contains("4.99") }, "\(all)")
            #expect(all.contains("Tapping and typing are unlimited for everyone."))
            #expect(all.contains("or buy voice answers without subscribing"))
            #expect(all.contains("Voice pack 100"))
            #expect(all.contains { $0.contains("Buy Voice pack 100 for") }, "\(all)")
            #expect(!all.contains { $0.contains("question") || $0.contains("Question") }, "no question wording left: \(all)")
        }
    }

    // WHY: released builds and the switch off keep the question limit; their
    // offer must read exactly as today.
    @Test("switch off: the offer keeps today's question wording and no unlimited line")
    func legacyOffer() async throws {
        let view = await PaywallView(storeManager: store(), limitError: nil, onDismiss: {}, initialPlan: .pack)
        #expect(!view.showsUnlimitedLine)
        try await ViewHosting.host(view) {
            let all = try texts(view.inspect())
            #expect(all.contains("1,000 questions a month"), "\(all)")
            #expect(all.contains("or buy questions without subscribing"))
            #expect(all.contains("100 Question Pack"))
            #expect(!all.contains("Tapping and typing are unlimited for everyone."))
            #expect(!all.contains { $0.contains("voice") }, "\(all)")
        }
    }

    // WHY (founder wording 2026-12-04): the Slovak offer and pack read exactly
    // as decided, with the plural the number needs.
    @Test("Slovak offer, pack and purchase confirmation read as the founder decided")
    func slovakWording() throws {
        #expect(try localized("sk") { String(localized: "\(1000) voice answers a month", bundle: $0, locale: $1) } == "1 000 hlasových odpovedí mesačne")
        var line = PaywallView.planLine(voiceAnswers: 1000, price: "4,99 €")
        line.locale = Locale(identifier: "sk")
        #expect(String(localized: line).replacingOccurrences(of: "\u{00A0}", with: " ").replacingOccurrences(of: "\u{202F}", with: " ")
            == "1 000 hlasových odpovedí mesačne za 4,99 €")
        #expect(try localized("sk") { String(localized: "Voice pack 100", bundle: $0, locale: $1) } == "Hlasový balík 100")
        #expect(try localized("sk") { String(localized: "Buy Voice pack 100 for \("1,99 €")", bundle: $0, locale: $1) } == "Kúp Hlasový balík 100 za 1,99 €")
        #expect(try localized("sk") { String(localized: "We added 100 voice answers for you.", bundle: $0, locale: $1) } == "Pridali sme ti 100 hlasových odpovedí.")
    }

    // WHY: the sign-in prompt after the pack shows what was bought; on the
    // voice-only limit that is voice answers, not "question credit".
    @Test("the sign-in prompt after the pack names voice answers only on the voice-only limit")
    func signInAfterPack() async throws {
        let bought = PurchaseState.success(productID: StoreProduct.packId)
        #expect(SignInPromptPurchase.credit(after: bought, voiceOnly: true) == .voiceCredit(voiceAnswers: 100))
        #expect(SignInPromptPurchase.credit(after: bought) == .credit(questionCount: 100))
        #expect(SignInPromptPurchase.voiceCredit(voiceAnswers: 100).analyticsKind == .credit, "analytics keep one kind for the pack")

        let sheet = ContextualSignInSheet(purchase: .voiceCredit(voiceAnswers: 100), authService: AuthService(baseURL: Config.apiBaseURL)) { _ in }
        try await ViewHosting.host(sheet) {
            let all = try texts(sheet.inspect())
            #expect(all.contains("Save your voice answers"), "\(all)")
            #expect(all.contains("voice answers"))
            #expect(!all.contains("Save your credit"))
        }
    }
}

// MARK: - Daily challenge reward

@MainActor
@Suite("Voice-only texts: daily challenge reward (#256)")
struct VoiceOnlyDailyRewardTests {
    private func section(voiceOnly: Bool) async -> HomeDailyChallengeSection {
        let config = AppConfigStore(fetch: {
            RemoteAppConfig(minVersionAppStore: nil, minVersionTestflight: nil, ordersEnabled: true, notice: nil, dailyChallengeEnabled: true)
        })
        await config.refresh()
        let network = MockNetworkService()
        network.stubbedDailyState = DailyChallengeState(date: "2026-10-15", language: "sk", status: .notPlayed, total: 5, summary: nil, bonusOffer: 10)
        let model = DailyChallengeViewModel(network: network, now: { Date(timeIntervalSince1970: 1_792_058_400) })
        await model.refreshToday(language: "sk")
        return HomeDailyChallengeSection(
            appConfig: config, viewModel: model, language: "sk",
            isStarting: false, isStartDisabled: false, voiceOnly: voiceOnly, onPlay: { _ in }
        )
    }

    // WHY: on the voice-only limit the server adds the daily reward to today's
    // voice answers; promising "questions" would promise nothing.
    @Test("Home promise: voice answers on the voice-only limit, questions with the switch off", arguments: [true, false])
    func homePromise(voiceOnly: Bool) async throws {
        let view = await section(voiceOnly: voiceOnly)
        try await ViewHosting.host(view) {
            let all = try texts(view.inspect())
            let expected = voiceOnly ? "Finish it and get 10 extra voice answers today." : "Finish it and play 10 extra questions today."
            #expect(all.contains(expected), "\(all)")
        }
    }

    @Test("round end reward line: voice answers on the voice-only limit, questions with the switch off", arguments: [true, false])
    func rewardLine(voiceOnly: Bool) throws {
        let line = DailyRewardLine(left: 10, voiceOnly: voiceOnly)
        let text = try line.inspect().find(ViewType.Text.self).string()
        #expect(text == (voiceOnly ? "As a reward you get 10 extra voice answers today." : "As a reward you get 10 extra questions today."))
    }

    // WHY: Slovak, Czech and Ukrainian change the noun with the number; one
    // fixed form reads as broken grammar.
    @Test("Slovak reward texts take the plural their number needs", arguments: [
        (1, "Dohraj ju a dnes máš 1 hlasovú odpoveď navyše.", "Za odmenu máš dnes 1 hlasovú odpoveď navyše."),
        (3, "Dohraj ju a dnes máš 3 hlasové odpovede navyše.", "Za odmenu máš dnes 3 hlasové odpovede navyše."),
        (10, "Dohraj ju a dnes máš 10 hlasových odpovedí navyše.", "Za odmenu máš dnes 10 hlasových odpovedí navyše."),
    ])
    func slovakPlurals(count: Int, promise: String, reward: String) throws {
        #expect(try localized("sk") { String(localized: "Finish it and get \(count) extra voice answers today.", bundle: $0, locale: $1) } == promise)
        #expect(try localized("sk") { String(localized: "As a reward you get \(count) extra voice answers today.", bundle: $0, locale: $1) } == reward)
    }

    // WHY: the round end says the reward aloud too; the spoken line must
    // match the screen in both positions.
    @Test("spoken round end names voice answers only on the voice-only limit")
    func spokenReward() {
        let voice = SpokenPrompt.setFinishedLine(correct: 3, total: 5, bonusQuestions: 10, voiceOnly: true, commands: [], language: .slovak)
        #expect(voice.contains("Za odmenu máš dnes 10 hlasových odpovedí navyše."), "\(voice)")
        let one = SpokenPrompt.setFinishedLine(correct: 3, total: 5, bonusQuestions: 1, voiceOnly: true, commands: [], language: .czech)
        #expect(one.contains("Za odměnu máš dnes 1 hlasovou odpověď navíc."), "\(one)")
        let legacy = SpokenPrompt.setFinishedLine(correct: 3, total: 5, bonusQuestions: 10, commands: [], language: .slovak)
        #expect(legacy.contains("Za odmenu máš dnes 10 otázok navyše."), "\(legacy)")
    }
}

// MARK: - Question limit states and the game together

@MainActor
@Suite("Voice-only texts: question limit states and the game together (#256)")
struct VoiceOnlyLimitStatesTests {
    // WHY: the voice-only limit has no question quota, so "N free questions
    // left this month" would name a limit the player does not have.
    @Test("round end upsell: never on the voice-only limit, as today with the switch off", arguments: [true, false])
    func upsell(voiceOnly: Bool) {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.usageInfo = usage(voiceOnly: voiceOnly, remaining: 3)
        #expect(CompletionView(viewModel: vm).upsellRemaining == (voiceOnly ? nil : 3))
    }

    private func room(voiceOnly: Bool) -> RoomViewModel {
        RoomViewModel(
            rooms: MockRoomService(), network: MockNetworkService(), audio: MockAudioService(), solo: .default,
            deviceId: "device", clock: AnyClock(TestClock()), isOffCellular: { true },
            usesVoiceOnlyLimit: { voiceOnly }
        )
    }

    // WHY (founder 2026-12-03): a game together never stops for a limit on
    // the new model; the "free questions are used up" alert and end note
    // must not show even if a stale flag arrives.
    @Test("game together: the question limit message only with the switch off", arguments: [true, false])
    func togetherQuota(voiceOnly: Bool) {
        let model = room(voiceOnly: voiceOnly)
        model.quotaReached = true
        #expect(model.showsQuotaReached == !voiceOnly)
    }

    // WHY: the start screen tells everyone how voice answers count in a game
    // together (only the host's own, guests never); today's build says nothing.
    @Test("game together start screen: the voice-only line only on the voice-only limit", arguments: [true, false])
    func togetherLine(voiceOnly: Bool) throws {
        let view = RoomStartView(viewModel: room(voiceOnly: voiceOnly))
        let found = (try? view.inspect().find(viewWithAccessibilityIdentifier: "room.voiceOnlyLine")) != nil
        #expect(found == voiceOnly)
        #expect(try localized("sk") {
            String(localized: "Only the host's own voice answers count toward the limit; guests play with no limit.", bundle: $0, locale: $1)
        } == "Do limitu sa rátajú len vlastné hlasové odpovede hostiteľa, hostia hrajú bez limitu.")
    }
}

// MARK: - Slovak says ťuknúť

@Suite("Slovak never says klepnúť (founder 2026-12-04)")
struct SlovakTapWordTests {
    // WHY: Slovak players read „ťuknúť“; „klepnúť“ is the Czech word. Czech
    // keeps „klepnout“, so only the Slovak rows are checked.
    @Test("no Slovak string in the catalog says klepnúť")
    func noKlepInSlovak() throws {
        let url = try #require(Bundle.main.url(forResource: "sk", withExtension: "lproj"))
        let strings = try #require(Bundle(url: url)?.path(forResource: "Localizable", ofType: "strings"))
        let table = try #require(NSDictionary(contentsOfFile: strings) as? [String: String])
        let offenders = table.values.filter { $0.lowercased().contains("klep") }
        #expect(offenders.isEmpty, "\(offenders)")
        #expect(!SpokenPrompt.voiceLimitLine(language: .slovak).contains("klep"))
        #expect(!SpokenPrompt.voiceLimitLine(language: .slovak, voiceOnly: true).contains("klep"))
    }
}
