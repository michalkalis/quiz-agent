//
//  VoiceOnlyPlanTests.swift
//  HangsTests
//
//  #256 voice-only limit (founder 2026-12-03): tapped and typed answers are
//  unlimited and only spoken answers are counted, so the plan card and the
//  Settings plan row count voice answers. The server says so with optional
//  /usage/me fields; without them (switch off, older server) every surface
//  must stay exactly as today, and a slow or failed /usage/me must never flash
//  the new counter.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

/// A /usage/me payload. `voiceRemaining` nil = the server sent no voice-only
/// fields (switch off or an older server).
nonisolated private func voiceOnlyUsage(
    premium: Bool = false,
    status: String? = nil,
    credits: Int = 0,
    voiceRemaining: Int? = 87,
    voiceLimit: Int? = nil
) -> UsageInfo {
    let limit = voiceLimit ?? (premium ? 1000 : 100)
    var usage = UsageInfo(
        userId: "test-subject", isPremium: premium,
        questionsUsed: 30, questionsLimit: premium ? 1000 : 150, remaining: premium ? 970 : 120,
        resetsAt: ISO8601DateFormatter().string(from: Date().addingTimeInterval(12 * 86400)),
        subscriptionStatus: status ?? (premium ? "active" : "none"), creditBalance: credits,
        // The old free-tier voice split rides along on the same payload.
        voiceAnswersUsed: 13, voiceAnswersLimit: premium ? nil : 30, voiceAnswersRemaining: premium ? nil : 17
    )
    if let voiceRemaining {
        usage.voiceOnly = true
        usage.monthlyVoiceLimit = limit
        usage.monthlyVoiceUsed = max(0, limit - voiceRemaining)
        usage.monthlyVoiceRemaining = voiceRemaining
    }
    return usage
}

private func has(_ id: String, in card: HomePlanCard) -> Bool {
    (try? card.inspect().find(viewWithAccessibilityIdentifier: id)) != nil
}

private func text(_ id: String, in card: HomePlanCard) throws -> String {
    try card.inspect().find(viewWithAccessibilityIdentifier: id).text().string()
}

// MARK: - Wire

@Suite("Voice-only limit: /usage/me decoding (#256)")
struct VoiceOnlyUsageDecodingTests {
    private let base = #""user_id":"u","is_premium":false,"questions_used":1,"questions_limit":150,"remaining":149,"resets_at":"x","subscription_status":"none","credit_balance":0"#

    // WHY: a server with the switch off (or an older one) sends none of the
    // fields; the app must keep the question counter, not show "0 voice answers".
    @Test("without the fields the usage decodes and stays on the question counter")
    func absentFieldsKeepToday() throws {
        let usage = try JSONDecoder().decode(UsageInfo.self, from: Data("{\(base)}".utf8))
        #expect(usage.voiceOnly == nil)
        #expect(usage.voiceOnlyAllowance == nil)
    }

    @Test("with the fields the voice counter is read, pack credits included")
    func presentFieldsDecode() throws {
        let json = #"{\#(base),"voice_only":true,"monthly_voice_limit":100,"monthly_voice_used":20,"monthly_voice_remaining":130}"#
        let usage = try JSONDecoder().decode(UsageInfo.self, from: Data(json.utf8))
        #expect(usage.monthlyVoiceUsed == 20)
        #expect(usage.voiceOnlyAllowance?.remaining == 130)
        #expect(usage.voiceOnlyAllowance?.limit == 100)
    }

    // WHY: only an explicit true with both numbers switches the surfaces; a
    // false flag or a partial payload must not invent a counter.
    @Test("voice_only false or a missing number keeps the question counter", arguments: [
        #","voice_only":false,"monthly_voice_limit":100,"monthly_voice_remaining":80"#,
        #","voice_only":true,"monthly_voice_limit":100"#,
        #","voice_only":true,"monthly_voice_remaining":80"#,
    ])
    func partialPayloadKeepsToday(extra: String) throws {
        let usage = try JSONDecoder().decode(UsageInfo.self, from: Data("{\(base)\(extra)}".utf8))
        #expect(usage.voiceOnlyAllowance == nil)
    }
}

// MARK: - Plan card

@Suite("Voice-only limit: plan card (#256)")
@MainActor
struct VoiceOnlyPlanCardTests {
    @Test("free player sees remaining/limit voice answers and one small line with the reset and that tapping and typing are unlimited")
    func freeCard() throws {
        let usage = voiceOnlyUsage()
        let card = HomePlanCard(usage: usage)
        let reset = try #require(HomeView.resetCountdown(usage))
        #expect(String(HomePlanVoiceBody<EmptyView, EmptyView>.title(remaining: 87, limit: 100, hasCredits: false).characters) == "87/100 voice answers")
        #expect(try text("home.planVoiceMeta", in: card) == "R\(reset.dropFirst()) · tapping and typing are unlimited")
        #expect(has("home.freePlanUpgrade", in: card), "the Plus link stays")
        // WHY: founder 2026-12-04, two lines and no meter; the old third line
        // is folded into the small line.
        #expect(!has("home.planVoiceUnlimited", in: card))
        // WHY: no question counter and no old "By voice: N of 30" line next to
        // the new counter, or the card would show two limits.
        #expect(!has("home.planPrimary", in: card))
        #expect(!has("home.planCaption", in: card))
        #expect(!has("home.planVoiceAnswers", in: card))
    }

    @Test("Trubbo Plus sees the same card with its own limit, pill and Manage link")
    func plusCard() throws {
        let usage = voiceOnlyUsage(premium: true, voiceRemaining: 870)
        let card = HomePlanCard(usage: usage)
        let reset = try #require(HomeView.resetCountdown(usage))
        #expect(String(HomePlanVoiceBody<EmptyView, EmptyView>.title(remaining: 870, limit: 1000, hasCredits: false).characters) == "870/\(1000.formatted()) voice answers")
        #expect(try text("home.planVoiceMeta", in: card) == "R\(reset.dropFirst()) · tapping and typing are unlimited")
        #expect(try text("home.planStatusPill", in: card) == "active")
        #expect(has("home.planManageCTA", in: card))
        #expect(!has("home.planMeta", in: card), "no question allowance line")
    }

    @Test("no voice answers left: the used-up line plus the small reset line, no question states")
    func spentCard() throws {
        let usage = voiceOnlyUsage(voiceRemaining: 0)
        let card = HomePlanCard(usage: usage)
        let reset = try #require(HomeView.resetCountdown(usage))
        #expect(try text("home.planVoiceTitle", in: card) == "Voice answers for this month are used up")
        #expect(try text("home.planVoiceMeta", in: card) == "R\(reset.dropFirst()) · tapping and typing are unlimited")
        #expect(!has("home.planPrimary", in: card))
    }

    // WHY: the remaining count already holds the pack credits, so "140/100"
    // would read wrong; the count stands alone and the small line says
    // the pack's voice answers never expire instead (#256: voice answers, not credits).
    @Test("with pack credits the count stands alone and the small line says the pack answers never expire")
    func creditsCard() throws {
        let usage = voiceOnlyUsage(credits: 40, voiceRemaining: 140)
        let card = HomePlanCard(usage: usage)
        let reset = try #require(HomeView.resetCountdown(usage))
        #expect(String(HomePlanVoiceBody<EmptyView, EmptyView>.title(remaining: 140, limit: 100, hasCredits: true).characters) == "140 voice answers")
        #expect(try text("home.planVoiceMeta", in: card) == "R\(reset.dropFirst()) · pack answers never expire")
        #expect(!has("home.planLegend", in: card))
    }

    @Test("a failed renewal keeps its payment notice on the voice-only limit")
    func graceKeepsPaymentNotice() throws {
        let card = HomePlanCard(usage: voiceOnlyUsage(premium: true, status: "grace", voiceRemaining: 500))
        #expect(!has("home.planVoiceTitle", in: card))
        #expect(has("home.planName", in: card))
    }

    @Test("the switch off leaves the free and Plus cards exactly as today")
    func switchOffKeepsToday() throws {
        let free = HomePlanCard(usage: voiceOnlyUsage(voiceRemaining: nil))
        #expect(try text("home.planPrimary", in: free) == "120")
        #expect(has("home.planVoiceAnswers", in: free))
        #expect(!has("home.planVoiceTitle", in: free))
        #expect(!has("home.planVoiceUnlimited", in: free))

        let plus = HomePlanCard(usage: voiceOnlyUsage(premium: true, voiceRemaining: nil))
        #expect(has("home.planMeta", in: plus))
        #expect(!has("home.planVoiceTitle", in: plus))
    }

    @Test("the fraction is emphasised, the words stay in the body type")
    func titleStyling() throws {
        let title = HomePlanVoiceBody<EmptyView, EmptyView>.title(remaining: 87, limit: 100, hasCredits: false)
        let number = try #require(title.range(of: "87/100"))
        #expect(title[number].font == .hangsHeading.monospacedDigit())
        let words = try #require(title.range(of: "voice answers"))
        #expect(title[words].font == .hangsBodyLG)
    }
}

// MARK: - Slow and failed /usage/me

@Suite("Voice-only limit: slow and failed /usage/me (#256)")
@MainActor
struct VoiceOnlyUsageNetworkTests {
    private func makeViewModel(_ mock: MockNetworkService, clock: TestClock<Duration>) -> QuizViewModel {
        mock.networkClock = AnyClock(clock)
        return QuizViewModel(
            networkService: mock,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock)
        )
    }

    @Test("while /usage/me is slow the card shows today's loading state, then the voice counter")
    func slowUsage() async throws {
        let mock = MockNetworkService()
        mock.stubbedUsage = voiceOnlyUsage()
        let hold = mock.hold(.getUsage)
        let vm = makeViewModel(mock, clock: TestClock())
        await pumpUntil({ hold.heldCount >= 1 }, "the launch usage fetch never started")

        let view = PlanSection(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "home.freePlanLoading")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "home.planVoiceTitle")) == nil)
        }

        hold.release()
        await pumpUntil({ vm.usageInfo?.voiceOnlyAllowance != nil }, "the held usage never landed")
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "home.planVoiceTitle")) != nil)
        }
    }

    @Test("a failed /usage/me with nothing loaded shows today's retry card, no voice counter")
    func failedUsage() async throws {
        let mock = MockNetworkService()
        mock.stubbedUsage = voiceOnlyUsage()
        mock.setNetworkCondition(.serverError(statusCode: 500), for: [.getUsage])
        let clock = TestClock()
        let vm = makeViewModel(mock, clock: clock)
        await pumpUntil({ mock.getUsageCallCount == 1 }, "the launch usage fetch never started")
        await clock.advance(by: .milliseconds(201))
        await pumpUntil({ mock.getUsageCallCount == 2 }, "the second attempt never fired")
        await clock.advance(by: .milliseconds(401))
        await pumpUntil({ vm.usageLoadState == .failed }, "the failure never surfaced")

        let view = PlanSection(viewModel: vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "home.freePlanRetryButton")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "home.planVoiceTitle")) == nil)
        }
    }

    // WHY: a refresh that fails must keep the card the player already saw,
    // never half-switch it to the new model.
    @Test("a failed refresh keeps the question card that was already showing")
    func failedRefreshKeepsCard() async throws {
        let mock = MockNetworkService()
        let today = voiceOnlyUsage(voiceRemaining: nil)
        mock.stubbedUsage = today
        let clock = TestClock()
        let vm = makeViewModel(mock, clock: clock)
        await pumpUntil({ vm.usageInfo == today }, "the first usage never loaded")

        mock.stubbedUsage = voiceOnlyUsage()
        mock.setNetworkCondition(.serverError(statusCode: 500), for: [.getUsage])
        let calls = mock.getUsageCallCount
        let refresh = Task { await vm.refreshUsage() }
        await pumpUntil({ mock.getUsageCallCount == calls + 1 }, "the refresh never started")
        await clock.advance(by: .milliseconds(201))
        await pumpUntil({ mock.getUsageCallCount == calls + 2 }, "the second attempt never fired")
        await clock.advance(by: .milliseconds(401))
        await refresh.value

        #expect(vm.usageInfo == today)
        let card = try HomePlanCard(usage: #require(vm.usageInfo))
        #expect(has("home.planPrimary", in: card))
        #expect(!has("home.planVoiceTitle", in: card))
    }
}

// MARK: - Settings plan row

@Suite("Voice-only limit: Settings plan row (#256)")
@MainActor
struct VoiceOnlySettingsRowTests {
    private func row(_ usage: UsageInfo) async throws -> String {
        let mock = MockNetworkService()
        mock.stubbedUsage = usage
        let vm = QuizViewModel(
            networkService: mock,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock())
        )
        await pumpUntil({ vm.usageInfo == usage }, "the stubbed usage never loaded")
        let view = SettingsView(viewModel: vm)
            .environmentObject(AppState(
                networkService: MockNetworkService(),
                audioService: MockAudioService(),
                persistenceStore: MockPersistenceStore()
            ))
            .environmentObject(NavigationModel())
        var value = ""
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let texts = try tree.find(viewWithAccessibilityIdentifier: "settings.subscription").findAll(ViewType.Text.self)
            value = texts.compactMap { try? $0.string() }.joined(separator: "|")
        }
        return value
    }

    @Test("free and Plus rows count voice answers on the voice-only limit, questions otherwise", arguments: [
        (voiceOnlyUsage(), "Free · 87 voice answers"),
        (voiceOnlyUsage(voiceRemaining: 0), "Free · 0 voice answers"),
        (voiceOnlyUsage(premium: true, voiceRemaining: 870), "Trubbo Plus · 870 voice answers"),
        (voiceOnlyUsage(voiceRemaining: nil), "Free · 120 of 150 left"),
        (voiceOnlyUsage(premium: true, voiceRemaining: nil), "Trubbo Plus · 970 of \(1000.formatted()) left"),
    ])
    func planRow(usage: UsageInfo, expected: String) async throws {
        let value = try await row(usage)
        #expect(value.contains(expected), "row read \(value)")
    }
}
