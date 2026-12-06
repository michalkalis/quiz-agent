//
//  StartSetupFlowTests.swift
//  HangsTests
//
//  #253 — the steps of the start setup and what they set (founder
//  2026-11-29/30, 2026-12-01). Nothing is picked in advance and a tap moves
//  on, so every setting on Home is one the player chose; a swipe goes back;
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

    // WHY: the founder's rule (2026-12-01) is that a tap on an answer moves
    // on by itself and nothing is preselected; every question must start
    // empty and the last tap must hand back exactly what was tapped.
    @Test("a tap picks and moves on; the last tap finishes")
    func tapAdvances() {
        var flow = flow()
        #expect(flow.step == .who)
        #expect(!flow.isAnswered(.who))
        #expect(flow.pick(StartSetupFlow.Who.thisPhone) == nil)
        #expect(flow.step == .pace)
        #expect(!flow.isAnswered(.pace), "the pace came preselected")
        #expect(flow.pick(StartSetupFlow.Pace.fast) == nil)
        #expect(flow.step == .sound)
        #expect(!flow.isAnswered(.sound), "the sound came preselected")
        #expect(flow.pick(StartSetupFlow.Sound.voice) == StartSetupFlow.Picks(who: .thisPhone, pace: .fast, sound: .voice))
    }

    // WHY: swiping back is the player's only way back (no back button); the
    // earlier pick must still show, and a tap on another answer replaces it.
    @Test("swipe back keeps the pick; a new tap replaces it and moves on")
    func swipeBackKeepsPick() {
        var flow = flow()
        _ = flow.pick(StartSetupFlow.Who.thisPhone)
        _ = flow.pick(StartSetupFlow.Pace.fast)
        flow.goBack()
        #expect(flow.step == .pace)
        #expect(flow.pace == .fast, "going back lost the pick")
        #expect(flow.stepIndex == 1)
        #expect(flow.pick(StartSetupFlow.Pace.explained) == nil)
        #expect(flow.step == .sound)
        #expect(flow.pick(StartSetupFlow.Sound.quiet) == StartSetupFlow.Picks(who: .thisPhone, pace: .explained, sound: .quiet))
    }

    // WHY: swiping forward past an unanswered question would let the player
    // finish with a setting nobody chose.
    @Test("swipe forward: only to a question already reached, never past an unanswered one")
    func cannotSwipePastUnanswered() {
        var flow = flow()
        #expect(!flow.canGoForward)
        flow.goForward()
        #expect(flow.step == .who, "swiped past an unanswered question")
        #expect(!flow.canGoBack)
        flow.goBack()
        #expect(flow.step == .who)

        _ = flow.pick(StartSetupFlow.Who.thisPhone)
        flow.goBack()
        #expect(flow.step == .who)
        flow.goForward()
        #expect(flow.step == .pace, "an answered question must let the player swipe on")
        #expect(!flow.canGoForward, "the pace is unanswered: the sound is not reachable yet")
        flow.goForward()
        #expect(flow.step == .pace)

        // The pager holds only these pages, so a swipe cannot land past them.
        #expect(flow.reachableSteps == [.who, .pace])
        flow.show(.sound)
        #expect(flow.step == .pace, "a swipe landed on an unanswered question's successor")
        flow.show(.who)
        #expect(flow.step == .who)
    }

    // WHY: a game together has its own rules, set by the host in the lobby;
    // asking pace and sound here would set nothing.
    @Test("Multiplayer: finishes at once")
    func multiplayerSkipsTheRest() {
        var flow = flow()
        #expect(flow.pick(StartSetupFlow.Who.multiplayer) == StartSetupFlow.Picks(who: .multiplayer, pace: nil, sound: nil))
    }

    // WHY: the kids' questions are picked by age (founder 2026-12-01), so
    // "With kids" asks it right away; since 2026-12-02 a round with kids can
    // be timed too (with more time), so the pace follows the age, and the
    // picked pace reaches Home. Going back to kids after answering the pace
    // as a solo player keeps that pace.
    @Test("With kids: the age, then the pace, then the sound")
    func kidsAskAgeThenPace() {
        var flow = flow()
        #expect(flow.pick(StartSetupFlow.Who.kids) == nil)
        #expect(flow.step == .age)
        #expect(flow.steps == [.who, .age, .pace, .sound])
        #expect(flow.pick(FamilyBand.kids7to9) == nil)
        #expect(flow.step == .pace)
        #expect(!flow.canGoForward, "the pace is not answered yet")
        flow.goBack()
        #expect(flow.step == .age)
        #expect(flow.band == .kids7to9, "going back keeps the age")
        #expect(flow.canGoForward, "the age is answered: a swipe reaches the pace")
        #expect(flow.pick(FamilyBand.kids4to6) == nil)
        #expect(flow.step == .pace)
        #expect(flow.pick(StartSetupFlow.Pace.fast) == nil)
        #expect(flow.step == .sound)
        #expect(flow.pick(StartSetupFlow.Sound.quiet) == StartSetupFlow.Picks(who: .kids, pace: .fast, sound: .quiet, band: .kids4to6))

        var changed = self.flow()
        _ = changed.pick(StartSetupFlow.Who.thisPhone)
        _ = changed.pick(StartSetupFlow.Pace.fast)
        changed.goBack()
        changed.goBack()
        _ = changed.pick(StartSetupFlow.Who.kids)
        #expect(changed.step == .age)
        _ = changed.pick(FamilyBand.kids10to12)
        #expect(changed.step == .pace)
        #expect(changed.pace == .fast, "the pace already picked stays picked")
        _ = changed.pick(StartSetupFlow.Pace.fast)
        #expect(changed.pick(StartSetupFlow.Sound.voice) == StartSetupFlow.Picks(who: .kids, pace: .fast, sound: .voice, band: .kids10to12))
    }

    // WHY: without family mode and the game together there is one answer to
    // "Who's playing?", and a question with one answer is not a question.
    @Test("one option: Who's playing? is skipped")
    func singleOptionSkipsWho() {
        var flow = flow([.thisPhone])
        #expect(flow.step == .pace)
        #expect(flow.steps == [.pace, .sound])
        #expect(!flow.canGoBack)
        _ = flow.pick(StartSetupFlow.Pace.explained)
        #expect(flow.pick(StartSetupFlow.Sound.voice) == StartSetupFlow.Picks(who: .thisPhone, pace: .explained, sound: .voice))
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

    // WHY: "With kids" must open Home in the family version with the age the
    // setup asked, stored where Home's Vek keeps it, so Home asks nothing more.
    @Test("with kids: Home in family mode with the setup's age")
    func kidsTurnFamilyOn() async {
        let store = MockPersistenceStore()
        let vm = makeViewModel(store: store)
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        vm.applyStartSetup(.init(who: .kids, pace: .fast, sound: .voice, band: .kids10to12))
        #expect(vm.isFamilyModeOn)
        #expect(vm.settings.quickGame, "the kids' pace is the Home pace")
        #expect(vm.familySettings.band == .kids10to12)
        #expect(!vm.showingFamilyBandSheet, "the setup already asked the age")

        store.familySettings = FamilySettings(isOn: false, band: .kids7to9)
        let known = makeViewModel(store: store)
        await known.refreshFamilyTopics(enabled: true, language: "sk")
        known.applyStartSetup(.init(who: .kids, pace: .explained, sound: .quiet))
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

    // MARK: - Next, preselection (2026-12-02)

    // WHY: the founder does not want the setup to rely on swiping; "Next"
    // must do what a tap on the picked answer does, and finish on the last.
    @Test("Next: moves on with the picked answer, finishes on the last question")
    func nextButton() {
        var flow = StartSetupFlow(preselected: .init(who: .thisPhone, pace: .explained, sound: .voice))
        flow.whoOptions = Self.all
        #expect(flow.canGoNext)
        #expect(flow.next() == nil)
        #expect(flow.step == .pace)
        #expect(flow.next() == nil)
        #expect(flow.isLastStep)
        #expect(flow.next() == .init(who: .thisPhone, pace: .explained, sound: .voice))

        var empty = StartSetupFlow()
        empty.whoOptions = Self.all
        #expect(!empty.canGoNext, "nothing picked on the first launch: Next waits")
        #expect(empty.next() == nil)
        #expect(empty.step == .who)
    }

    // WHY: a refused microphone turns "Audio mode: on" into off in place;
    // the player must see that and finish with "Done", not be moved on.
    @Test("select: changes the sound without moving on")
    func selectSound() {
        var flow = StartSetupFlow(preselected: .init(who: .thisPhone, pace: .fast, sound: .voice))
        flow.whoOptions = Self.all
        _ = flow.next()
        _ = flow.next()
        flow.select(.quiet)
        #expect(flow.step == .sound)
        #expect(flow.next() == .init(who: .thisPhone, pace: .fast, sound: .quiet))
    }

    // WHY: the returning setup opens on how the app plays now, so keeping
    // everything is one tap per question and "changed" in analytics means
    // the player really changed something.
    @Test("preselection: the Home settings; Multiplayer only when last picked and offered")
    func preselection() {
        let vm = makeViewModel()
        vm.settings.quickGame = true
        vm.settings.silentMode = true
        #expect(vm.startSetupPreselection(lastWho: nil, options: Self.all)
            == .init(who: .thisPhone, pace: .fast, sound: .quiet))
        #expect(vm.startSetupPreselection(lastWho: .multiplayer, options: Self.all)
            == .init(who: .multiplayer, pace: nil, sound: nil))
        #expect(vm.startSetupPreselection(lastWho: .multiplayer, options: [.thisPhone])
            == .init(who: .thisPhone, pace: .fast, sound: .quiet))
    }

    // MARK: - The screen

    // WHY (founder 2026-12-02): the first launch starts with nothing picked,
    // but must never rely on swiping alone: "Next" sits at the bottom, off
    // until an answer, "Skip" at the top, and the AI services disclosure is
    // on the first question because it is the first thing the player sees.
    @Test("first launch: nothing picked, Next off until an answer, Skip and the disclosure there")
    func screenStartsEmpty() async throws {
        let view = StartSetupView(whoOptions: Self.all, isFirstLaunch: true, actions: .inert)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(text: "Who's playing?") }
            for who in Self.all {
                #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "setup.who.\(who.rawValue)") }
            }
            let next = try tree.find(viewWithAccessibilityIdentifier: "setup.next")
            #expect(next.isDisabled(), "Next must wait for an answer on the first launch")
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "setup.skip") }
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "setup.aiDisclosure") }
            #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: "setup.privacyPolicy") }
        }
    }

    // WHY: a returning player keeps their answers with one tap of "Next";
    // the disclosure belongs to the first launch only.
    @Test("returning: answers preselected, Next on, no disclosure")
    func returningScreenPreselected() async throws {
        let preselected = StartSetupFlow.Picks(who: .thisPhone, pace: .fast, sound: .quiet)
        let view = StartSetupView(whoOptions: Self.all, flow: StartSetupFlow(preselected: preselected), actions: .inert)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let next = try tree.find(viewWithAccessibilityIdentifier: "setup.next")
            #expect(!next.isDisabled(), "a preselected answer can be kept with Next")
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: "setup.aiDisclosure") }
        }
    }

    // MARK: - Home summary

    // WHY: the card shows what will be played before Start, with the setup's
    // words, so the player can check it without opening anything.
    @Test("Home summary: pace, sound and the number of questions; kids: who, pace and sound")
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
        family.settings.quickGame = true
        #expect(family.playStyleSummary == [.kids, .pace(.fast), .sound(.voice)])
    }

    @Test("Home summary reads as one line in the screen's language")
    func homeSummaryText() throws {
        let text = HomePlayStyleCard.summaryText([.pace(.explained), .sound(.voice), .questions(8)])
        #expect(try text.inspect().text().string(locale: Locale(identifier: "sk")) == "Na pohodu · Audio zapnuté · 8 otázok")
        #expect(try text.inspect().text().string(locale: Locale(identifier: "en")) == "Relaxed · Audio on · 8 questions")
        let timed = HomePlayStyleCard.summaryText([.pace(.fast), .sound(.quiet), .questions(8)])
        #expect(try timed.inspect().text().string(locale: Locale(identifier: "cs")) == "Na čas · Audio vypnuté · 8 otázek")
        let kids = HomePlayStyleCard.summaryText([.kids, .pace(.fast), .sound(.quiet)])
        #expect(try kids.inspect().text().string(locale: Locale(identifier: "cs")) == "S dětmi · Na čas · Audio vypnuté")
    }
}
