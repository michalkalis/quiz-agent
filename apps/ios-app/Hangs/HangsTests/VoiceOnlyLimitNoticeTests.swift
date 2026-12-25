//
//  VoiceOnlyLimitNoticeTests.swift
//  HangsTests
//
//  #256 voice-only limit (founder 2026-12-04): only spoken answers are
//  metered. When they run out the quiz goes on by tapping and typing, a
//  narrow notice stays above the answers with "More voice" (the paywall), and
//  Trubbo Plus is asked once a month before its voice answers start spending
//  Voice pack credits. The rules guarded here: the game is never blocked, the
//  offer returns to the same question, a purchase gives voice back, a slow or
//  failed /usage keeps the game playable, "Play without voice" spends
//  nothing, and without `voice_only` everything stays as before.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

/// A /usage/me payload on the voice-only model.
private nonisolated func usage(
    plus: Bool = false,
    credits: Int = 0,
    used: Int,
    limit: Int? = nil,
    resetsAt: String = voiceTestResetsAt
) -> UsageInfo {
    let monthly = limit ?? (plus ? 1000 : 100)
    var info = UsageInfo(
        userId: "u1", isPremium: false, questionsUsed: 40, questionsLimit: plus ? 1000 : 150, remaining: 110,
        resetsAt: resetsAt, subscriptionStatus: plus ? "active" : "none", creditBalance: credits,
        voiceAnswersUsed: used, voiceAnswersLimit: plus || credits > 0 ? nil : 30,
        voiceAnswersRemaining: plus || credits > 0 ? nil : max(0, 30 - used)
    )
    info.voiceOnly = true
    info.monthlyVoiceLimit = monthly
    info.monthlyVoiceUsed = used
    info.monthlyVoiceRemaining = max(0, monthly - used) + credits
    return info
}

@Suite("#256 voice-only limit: notice and Plus warning")
@MainActor
struct VoiceOnlyLimitNoticeTests {
    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let store: MockPersistenceStore
        let analytics: MockAnalyticsClient
        let clock: TestClock<Duration>
    }

    private func makeRig(store: MockPersistenceStore = MockPersistenceStore(), usage start: UsageInfo?) async -> Rig {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        network.networkClock = AnyClock(clock)
        network.stubbedUsage = start
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let analytics = MockAnalyticsClient()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: store,
            silenceDetectionService: MockSilenceDetectionService(),
            isLocallyEntitled: { false },
            clock: AnyClock(clock),
            analytics: analytics
        )
        // Settle the launch reconcile so a later refresh issues its own fetch.
        await pumpUntil({ !vm.entitlementReconciler.isReconciling }, "launch reconcile never settled")
        vm.usageInfo = start
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.quizState = .askingQuestion
        return Rig(vm: vm, network: network, store: store, analytics: analytics, clock: clock)
    }

    private func refuseVoice(_ rig: Rig) async {
        rig.network.submitVoiceAnswerError = NetworkError.voiceLimitReached(voiceTestRefusal)
        await rig.vm.toggleRecording()
        rig.vm.mockSilence?.simulateAnswerAudio(Data(count: 32000))
        await rig.vm.toggleRecording()
        await pumpUntil({ rig.vm.quizState == .askingQuestion }, "the refused answer did not return to the question")
    }

    // MARK: - Notice

    // WHY: decision 1, voice runs out mid-game and the game goes on; the
    // notice stays above the answers on every question, not once a month.
    @Test("a refusal mid-game shows the notice on this and every later question")
    func refusalShowsNoticeThroughTheGame() async {
        let rig = await makeRig(usage: usage(used: 99))
        await refuseVoice(rig)

        #expect(rig.vm.showsVoiceLimitNotice)
        #expect(rig.vm.activeErrorModel == nil)
        #expect(rig.vm.showPaywall == false, "never a hard paywall over the question")

        rig.vm.currentQuestion = Fixtures.makeQuestion(id: "q_002")
        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsVoiceLimitNotice, "the notice must stay while voice is used up")
        #expect(rig.vm.thinkingTimeCountdown == 0, "no countdown towards a mic that cannot open")
        await rig.vm.resubmitAnswer("4")
        #expect(rig.vm.quizState.isShowingResult, "the question must stay answerable by typing")
    }

    // WHY: decision 1, a game that starts with nothing left shows the notice
    // on the first question and never opens the mic.
    @Test("a game that starts with 0 remaining shows the notice at once")
    func noticeFromTheStart() async {
        let rig = await makeRig(usage: usage(used: 100))

        rig.vm.startRecordingOrTimer()
        await rig.clock.advance(by: .seconds(60))

        #expect(rig.vm.showsVoiceLimitNotice)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.network.submitVoiceAnswerCallCount == 0)
    }

    // WHY: Plus without credits is limited too and gets the same notice,
    // whose wording has no "free" in it.
    @Test("Plus without credits at its limit gets the notice, not the warning")
    func plusWithoutCreditsGetsNotice() async {
        let rig = await makeRig(usage: usage(plus: true, used: 1000))

        rig.vm.startRecordingOrTimer()

        #expect(rig.vm.showsVoiceLimitNotice)
        #expect(rig.vm.showsPlusVoiceWarning == false)
    }

    @Test("the notice reads the voice-only line and offers More voice")
    func noticeView() async throws {
        let rig = await makeRig(usage: usage(used: 100))
        rig.vm.startRecordingOrTimer()
        let view = QuestionView(viewModel: rig.vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect((try? tree.find(text: "Voice answers for this month are used up. Keep playing by tapping or typing.")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "question.voiceLimitMoreVoice")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "question.voiceLimitPlus")) == nil)
        }
    }

    // WHY: the offer never blocks the game: dismissing it lands on the same
    // question, still answerable.
    @Test("More voice opens the offer; dismissing it returns to the same question")
    func offerReturnsToQuestion() async {
        let rig = await makeRig(usage: usage(used: 100))
        rig.vm.startRecordingOrTimer()

        rig.vm.openPaywallFromVoiceLimitNotice()
        #expect(rig.vm.showPaywall)
        #expect(rig.analytics.events(named: "paywall_viewed") == [.paywallViewed(source: .voiceLimit)])

        rig.vm.showPaywall = false // the sheet's dismissal
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.vm.currentQuestion?.id == "q_001")
        #expect(rig.vm.showsVoiceLimitNotice)
    }

    // WHY: a player who just bought the Voice pack gets voice back on the
    // same question: the notice goes and the mic opens.
    @Test("a purchase removes the notice and re-enables the mic")
    func purchaseGivesVoiceBack() async {
        let rig = await makeRig(usage: usage(used: 100))
        await refuseVoice(rig)
        let purchases = MockPurchaseService()
        purchases.stubbedPurchaseOutcome = .success(unlimitedActive: false)
        let store = StoreManager(purchaseService: purchases)
        store.onPurchaseSuccess = { await rig.vm.notifyPremiumPurchased() } // AppState's bridge
        rig.vm.openPaywallFromVoiceLimitNotice()

        rig.network.stubbedUsage = usage(credits: 100, used: 100)
        await store.purchase(productID: StoreProduct.packId)
        rig.vm.showPaywall = false

        #expect(rig.vm.showsVoiceLimitNotice == false)
        rig.network.submitVoiceAnswerError = nil
        await rig.vm.toggleRecording()
        #expect(rig.vm.quizState == .recording, "voice was bought, the mic must open")
    }

    // WHY: a slow /usage after the purchase must never freeze the question:
    // while it is held the player can still answer by typing.
    @Test("a held usage refresh keeps the question playable")
    func slowUsageRefreshKeepsPlaying() async {
        let rig = await makeRig(usage: usage(used: 100))
        await refuseVoice(rig)
        let hold = rig.network.hold(.getUsage)

        let refresh = Task { await rig.vm.refreshUsage() }
        await pumpUntil { hold.heldCount == 1 }
        #expect(rig.vm.showsVoiceLimitNotice)
        await rig.vm.resubmitAnswer("4")
        #expect(rig.vm.quizState.isShowingResult)

        hold.release()
        await refresh.value
    }

    // WHY: a failed refresh must not lift the notice (the mic would meet the
    // refusal again) nor end the game.
    @Test("a failed usage refresh keeps the notice and the game")
    func failedUsageRefreshKeepsPlaying() async {
        let rig = await makeRig(usage: usage(used: 100))
        await refuseVoice(rig)
        rig.network.setNetworkCondition(.offline, for: [.getUsage])

        let refresh = Task { await rig.vm.refreshUsage() }
        await advanceUntil(rig.clock, limit: .seconds(5)) { rig.network.getUsageCallCount >= 3 }
        await refresh.value

        #expect(rig.vm.showsVoiceLimitNotice)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.vm.activeErrorModel == nil)
    }

    // MARK: - Plus warning

    // WHY: decision 2, Plus is told before credits are spent, once a month,
    // and the mic waits for the answer.
    @Test("Plus at its limit with credits: warned once a month, the mic waits")
    func plusWarningOncePerMonth() async {
        let rig = await makeRig(usage: usage(plus: true, credits: 40, used: 1000))

        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsPlusVoiceWarning)
        #expect(rig.vm.plusMonthlyVoiceLimit == 1000)
        #expect(rig.vm.thinkingTimeCountdown == 0, "nothing may open before the player chose")
        #expect(rig.vm.showsVoiceLimitNotice == false, "credits left: voice is not used up")
        #expect(rig.store.plusVoiceWarningMonth == voiceTestResetsAt)

        rig.vm.continueByVoiceAfterPlusWarning()
        rig.vm.currentQuestion = Fixtures.makeQuestion(id: "q_002")
        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsPlusVoiceWarning == false, "once a month, never per question")
    }

    @Test("a month that already had the warning starts without it; a new month warns again")
    func plusWarningNewMonth() async {
        let store = MockPersistenceStore()
        store.setPlusVoiceWarningMonth(voiceTestResetsAt)
        let rig = await makeRig(store: store, usage: usage(plus: true, credits: 40, used: 1000))

        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsPlusVoiceWarning == false)

        rig.vm.usageInfo = usage(plus: true, credits: 40, used: 1000, resetsAt: "2027-01-01T00:00:00+00:00")
        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsPlusVoiceWarning)
    }

    @Test("Keep using voice: the question goes on and the mic opens")
    func keepUsingVoice() async {
        let rig = await makeRig(usage: usage(plus: true, credits: 40, used: 1000))
        rig.vm.startRecordingOrTimer()

        rig.vm.continueByVoiceAfterPlusWarning()

        #expect(rig.vm.showsPlusVoiceWarning == false)
        await pumpUntil({ rig.vm.thinkingTimeCountdown > 0 }, "the think window must start as it would have")
        await rig.vm.toggleRecording()
        #expect(rig.vm.quizState == .recording)
    }

    // WHY: "Play without voice" must spend nothing for the rest of THIS quiz,
    // and only this one.
    @Test("Play without voice: no mic for this quiz, voice back in the next")
    func playWithoutVoice() async {
        let rig = await makeRig(usage: usage(plus: true, credits: 40, used: 1000))
        rig.vm.startRecordingOrTimer()

        rig.vm.playWithoutVoiceAfterPlusWarning()
        #expect(rig.vm.showsPlusVoiceWarning == false)
        rig.vm.currentQuestion = Fixtures.makeQuestion(id: "q_002")
        rig.vm.startRecordingOrTimer()
        await rig.vm.toggleRecording()
        await rig.clock.advance(by: .seconds(60))

        #expect(rig.vm.quizState == .askingQuestion, "the mic opened after Play without voice")
        #expect(rig.vm.isMicClosedForAnswers)
        #expect(rig.network.submitVoiceAnswerCallCount == 0)
        #expect(rig.vm.showsVoiceLimitNotice == false, "voice is off by choice, not used up")
        #expect(rig.network.synthesizedTexts.isEmpty, "nothing to announce")
        await rig.vm.resubmitAnswer("4")
        #expect(rig.vm.quizState.isShowingResult)

        rig.vm.currentSession = Fixtures.makeActiveSession(id: "next_quiz")
        rig.vm.quizState = .askingQuestion
        #expect(rig.vm.isMicClosedForAnswers == false, "the choice was for one quiz only")
    }

    // MARK: - Without voice_only

    // WHY: with the server switch off nothing may change: the notice comes
    // once a month on the question that ran out, with the Plus link.
    @Test("voice_only absent: the old once-a-month notice with the Plus link")
    func legacyNoticeUnchanged() async throws {
        let rig = await makeRig(usage: voiceTestUsage(voiceRemaining: 30))
        await refuseVoice(rig)

        #expect(rig.vm.showsVoiceLimitNotice)
        let view = QuestionView(viewModel: rig.vm)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect((try? tree.find(text: "This month's free voice answers are used up. Keep playing by typing or tapping.")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "question.voiceLimitPlus")) != nil)
            #expect((try? tree.find(viewWithAccessibilityIdentifier: "question.voiceLimitMoreVoice")) == nil)
        }
        rig.vm.currentQuestion = Fixtures.makeQuestion(id: "q_002")
        #expect(rig.vm.showsVoiceLimitNotice == false, "the old model says it once")
    }

    @Test("voice_only absent: Plus with credits is never warned and keeps the mic")
    func legacyPlusNoWarning() async {
        var legacy = usage(plus: true, credits: 40, used: 1000)
        legacy.voiceOnly = nil
        legacy.monthlyVoiceLimit = nil
        legacy.monthlyVoiceUsed = nil
        legacy.monthlyVoiceRemaining = nil
        let rig = await makeRig(usage: legacy)

        rig.vm.startRecordingOrTimer()
        #expect(rig.vm.showsPlusVoiceWarning == false)
        await rig.vm.toggleRecording()
        #expect(rig.vm.quizState == .recording)
    }

    // MARK: - The read's own tail (the closure AudioDeviceState calls)

    // WHY: the tail of a question read (spoken or silent) used to arm the
    // think window directly and skip both guards above, so a Plus player on
    // credits never got the alert and a player without voice still saw a
    // countdown towards a mic that cannot open. Driven through the closure
    // handed to AudioDeviceState, not `startRecordingOrTimer`.
    @Test("after a read, Plus on credits is warned and no think window starts")
    func readTailWarnsPlusOnCredits() async {
        let rig = await makeRig(usage: usage(plus: true, credits: 40, used: 1000))

        rig.vm.audioDeviceState.startThinkingTimeCountdown(false)

        #expect(rig.vm.showsPlusVoiceWarning, "credits must not be spent before the player was asked")
        #expect(rig.vm.taskBag.contains(.thinkingTime) == false)
        #expect(rig.vm.thinkingTimeCountdown == 0)
    }

    @Test("after a read, voice used up: no think window, the notice shows")
    func readTailWithVoiceUsedUp() async {
        let rig = await makeRig(usage: usage(used: 100))

        rig.vm.audioDeviceState.startThinkingTimeCountdown(false)
        rig.vm.audioDeviceState.startThinkingTimeCountdown(true)

        #expect(rig.vm.showsVoiceLimitNotice)
        #expect(rig.vm.taskBag.contains(.thinkingTime) == false, "no countdown towards a mic that cannot open")
        #expect(rig.vm.thinkingTimeCountdown == 0)
    }

    @Test("after a read, the normal case still starts the think window; a silent read waits first")
    func readTailNormalCase() async {
        let rig = await makeRig(usage: usage(used: 10))

        rig.vm.audioDeviceState.startThinkingTimeCountdown(false)
        #expect(rig.vm.taskBag.contains(.thinkingTime))
        #expect(rig.vm.thinkingTimeCountdown == 0, "a spoken read has no reading pause")

        rig.vm.audioDeviceState.startThinkingTimeCountdown(true)
        #expect(rig.vm.taskBag.contains(.thinkingTime))
        #expect(rig.vm.thinkingTimeCountdown > 0, "a silent read starts full and still during the reading pause")
    }
}
