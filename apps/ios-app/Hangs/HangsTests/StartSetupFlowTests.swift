//
//  StartSetupFlowTests.swift
//  HangsTests
//
//  #253 — the steps of the start setup and what they set (founder
//  2026-11-29/30). Nothing is picked in advance and the button stays off
//  until the player picks, so every setting on Home is one the player chose;
//  "Multiplayer" goes straight to the Together tab (the host sets the rules
//  there) and "With kids" skips the pace, which a family round does not have.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@MainActor
private func makeViewModel(store: MockPersistenceStore = MockPersistenceStore(), analytics: MockAnalyticsClient = MockAnalyticsClient()) -> QuizViewModel {
    let network = Fixtures.makeFullMockNetwork { $0.stubbedFamilyTopics = FamilyModeFixtures.topics }
    return QuizViewModel(
        networkService: network,
        audioService: MockAudioService(),
        persistenceStore: store,
        silenceDetectionService: MockSilenceDetectionService(),
        clock: AnyClock(TestClock()),
        analytics: analytics
    )
}

@Suite("Start setup: steps")
@MainActor
struct StartSetupFlowTests {
    private static let all: [StartSetupFlow.Who] = [.thisPhone, .kids, .multiplayer]

    private func flow(_ options: [StartSetupFlow.Who] = Self.all) -> StartSetupFlow {
        var flow = StartSetupFlow()
        flow.whoOptions = options
        return flow
    }

    // MARK: - Steps

    // WHY: the founder's rule is that nothing is preselected; Next before a
    // pick would carry a default the player never chose.
    @Test("each step: Next stays off until a pick")
    func buttonNeedsPick() {
        var flow = flow()
        #expect(flow.step == .who)
        #expect(!flow.canContinue)
        #expect(flow.advance() == nil)
        #expect(flow.step == .who, "Next without a pick moved on")

        flow.pick(StartSetupFlow.Who.thisPhone)
        #expect(flow.canContinue)
        #expect(flow.advance() == nil)
        #expect(flow.step == .pace)
        #expect(!flow.canContinue)

        flow.pick(StartSetupFlow.Pace.fast)
        _ = flow.advance()
        #expect(flow.step == .sound)
        #expect(!flow.canContinue)
        #expect(flow.isLastStep)

        flow.pick(StartSetupFlow.Sound.voice)
        #expect(flow.advance() == StartSetupFlow.Picks(who: .thisPhone, pace: .fast, sound: .voice))
    }

    // WHY: a game together has its own rules, set by the host in the lobby;
    // asking pace and sound here would set nothing.
    @Test("Multiplayer: finishes at once")
    func multiplayerSkipsTheRest() {
        var flow = flow()
        flow.pick(StartSetupFlow.Who.multiplayer)
        #expect(flow.isLastStep, "the button must read Done")
        #expect(flow.steps == [.who])
        #expect(flow.advance() == StartSetupFlow.Picks(who: .multiplayer, pace: nil, sound: nil))
    }

    // WHY: a round with kids always explains its answers; the quick game does
    // not apply to it, so the pace is not asked.
    @Test("With kids: the pace is skipped, the sound is asked")
    func kidsSkipPace() {
        var flow = flow()
        flow.pick(StartSetupFlow.Who.kids)
        _ = flow.advance()
        #expect(flow.step == .sound)
        #expect(flow.steps == [.who, .sound])
        flow.pick(StartSetupFlow.Sound.quiet)
        #expect(flow.advance() == StartSetupFlow.Picks(who: .kids, pace: nil, sound: .quiet))
    }

    // WHY: without family mode and the game together there is one answer to
    // "Who's playing?", and a question with one answer is not a question.
    @Test("one option: Who's playing? is skipped")
    func singleOptionSkipsWho() {
        var flow = flow([.thisPhone])
        #expect(flow.step == .pace)
        #expect(flow.steps == [.pace, .sound])
        flow.pick(StartSetupFlow.Pace.explained)
        _ = flow.advance()
        flow.pick(StartSetupFlow.Sound.voice)
        #expect(flow.advance() == StartSetupFlow.Picks(who: .thisPhone, pace: .explained, sound: .voice))
    }

    // WHY: the family topics load after the setup is up; a late "With kids"
    // must still be offered while the player is on the first question.
    @Test("an option that arrives late joins the first question")
    func lateOption() {
        var flow = flow([.thisPhone])
        #expect(flow.step == .pace)
        flow.whoOptions = [.thisPhone, .kids]
        #expect(flow.step == .who)
    }

    // MARK: - Options

    @Test("Who's playing? offers kids only with family topics, together only with its switch")
    func whoOptions() async {
        let vm = makeViewModel()
        #expect(vm.startSetupWhoOptions(multiplayerEnabled: false) == [.thisPhone])
        #expect(vm.startSetupWhoOptions(multiplayerEnabled: true) == [.thisPhone, .multiplayer])
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        #expect(vm.startSetupWhoOptions(multiplayerEnabled: true) == [.thisPhone, .kids, .multiplayer])
    }

    // MARK: - What the picks set

    // WHY: the picks are the settings Home plays with; they must survive the
    // next launch like any other Home setting.
    @Test("this phone: the pace and the sound become the Home settings, saved")
    func picksSaved() {
        let store = MockPersistenceStore()
        let vm = makeViewModel(store: store)
        vm.applyStartSetup(.init(who: .thisPhone, pace: .fast, sound: .quiet))
        #expect(vm.settings.quickGame)
        #expect(vm.settings.silentMode)
        #expect(store.savedSettings?.quickGame == true)
        #expect(store.savedSettings?.silentMode == true)

        vm.applyStartSetup(.init(who: .thisPhone, pace: .explained, sound: .voice))
        #expect(!vm.settings.quickGame)
        #expect(!vm.settings.silentMode)
    }

    // WHY: "With kids" must open Home in the family version; the first time,
    // Home asks the age before it can.
    @Test("with kids: Home in family mode, the age asked the first time")
    func kidsTurnFamilyOn() async {
        let store = MockPersistenceStore()
        let vm = makeViewModel(store: store)
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        vm.applyStartSetup(.init(who: .kids, pace: nil, sound: .voice))
        #expect(vm.showingFamilyBandSheet, "no age yet: Home must ask for it")

        store.familySettings = FamilySettings(isOn: false, band: .kids7to9)
        let known = makeViewModel(store: store)
        await known.refreshFamilyTopics(enabled: true, language: "sk")
        known.applyStartSetup(.init(who: .kids, pace: nil, sound: .quiet))
        #expect(known.isFamilyModeOn)
        #expect(known.settings.silentMode)
    }

    // WHY: "This phone" after a round with kids must leave the family version.
    @Test("this phone: family mode off")
    func thisPhoneLeavesFamily() async {
        let store = MockPersistenceStore()
        store.familySettings = FamilySettings(isOn: true, band: .kids7to9)
        let vm = makeViewModel(store: store)
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        #expect(vm.isFamilyModeOn)
        vm.applyStartSetup(.init(who: .thisPhone, pace: .fast, sound: .voice))
        #expect(!vm.isFamilyModeOn)
    }

    // WHY: the host sets the game's rules; choosing to play together must
    // not overwrite the solo settings.
    @Test("multiplayer: the solo settings stay")
    func multiplayerKeepsSettings() {
        let vm = makeViewModel()
        vm.settings.quickGame = true
        vm.applyStartSetup(.init(who: .multiplayer, pace: nil, sound: nil))
        #expect(vm.settings.quickGame)
    }

    // MARK: - The screen

    // WHY: the visible rule, nothing preselected and no way past a question
    // without answering it, must hold on the real screen too.
    @Test("the screen: no option selected and Next disabled at first")
    func screenStartsEmpty() async throws {
        let view = StartSetupView(whoOptions: Self.all) { _ in }
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(text: "Who's playing?") }
            for who in Self.all {
                #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "setup.who.\(who.rawValue)") }
            }
            let next = try tree.find(viewWithAccessibilityIdentifier: "setup.next")
            #expect(next.isDisabled())
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "setup.close") }
        }
    }

    // MARK: - Home summary

    // WHY: the card shows what will be played before Start, with the setup's
    // words, so the player can check it without opening anything.
    @Test("Home summary: pace, sound and the number of questions; kids: who and sound")
    func homeSummary() async {
        let store = MockPersistenceStore()
        let vm = makeViewModel(store: store)
        vm.settings.quickGame = true
        vm.settings.numberOfQuestions = 8
        #expect(vm.playStyleSummary == [.pace(.fast), .sound(.voice), .questions(8)])
        vm.settings.quickGame = false
        vm.settings.silentMode = true
        #expect(vm.playStyleSummary == [.pace(.explained), .sound(.quiet), .questions(8)])

        store.familySettings = FamilySettings(isOn: true, band: .kids7to9)
        let family = makeViewModel(store: store)
        await family.refreshFamilyTopics(enabled: true, language: "sk")
        family.settings.silentMode = false
        #expect(family.playStyleSummary == [.kids, .sound(.voice)])
    }

    @Test("Home summary reads as one line in the screen's language")
    func homeSummaryText() throws {
        let text = HomePlayStyleCard.summaryText([.pace(.fast), .sound(.voice), .questions(8)])
        #expect(try text.inspect().text().string(locale: Locale(identifier: "sk")) == "Rýchlo · Hlasom · 8 otázok")
        #expect(try text.inspect().text().string(locale: Locale(identifier: "en")) == "Fast · By voice · 8 questions")
        let kids = HomePlayStyleCard.summaryText([.kids, .sound(.quiet)])
        #expect(try kids.inspect().text().string(locale: Locale(identifier: "cs")) == "S dětmi · Potichu")
    }
}
