//
//  HomeSetupTests.swift
//  HangsTests
//
//  #257.3 (founder 2026-12-08): Home is the game setup screen. Why these
//  matter:
//  - a new player starts without voice and with a countdown, but a player
//    who already had settings must not lose their voice or their pace;
//  - the tiles are the old "Audio mode" and "Game mode": the same settings,
//    the same analytics, the same start request;
//  - the rows follow the tiles (countdown, volume) and the kids switch
//    (no difficulty or question count with kids), and everything the closed
//    "How you play" sheet offered is still reachable.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("#257.3 Home setup: defaults and migration")
@MainActor
struct HomeSetupDefaultsTests {
    // WHY: founder 2026-12-20: a new player starts with voice on, quick game.
    @Test("a fresh install starts with Voice on and Timed on")
    func freshInstall() {
        let store = PersistenceStore(userDefaults: UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!, phoneLanguage: "en")
        let settings = store.loadSettings()
        #expect(!settings.silentMode, "voice is on for a new player")
        #expect(settings.quickGame, "the game is timed for a new player")
    }

    // WHY: the player has not saved anything yet, so a second launch must not
    // turn the default into something else.
    @Test("a fresh install that launches twice without a change still has voice on")
    func freshInstallSecondLaunch() {
        let defaults = UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!
        _ = PersistenceStore(userDefaults: defaults, phoneLanguage: "en").loadSettings()
        let second = PersistenceStore(userDefaults: defaults, phoneLanguage: "en").loadSettings()
        #expect(!second.silentMode)
        #expect(second.quickGame)
    }

    // WHY: a 1.4 player who never changed a setting has nothing saved but
    // started without voice; the update must not switch the mic on for them.
    @Test("a 1.4 install with nothing saved keeps voice off after the update")
    func updatedInstallWithoutSavedSettings() {
        let defaults = UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!
        // What 1.4 left behind on its first launch: the language marker only.
        defaults.set(true, forKey: "quiz_language_follows_phone_231")
        let settings = PersistenceStore(userDefaults: defaults, phoneLanguage: "en").loadSettings()
        #expect(settings.silentMode)
        #expect(settings.quickGame)
    }

    // WHY: a player who saved voice off keeps it, whatever the new default.
    @Test("saved settings with voice off are not turned on")
    func savedVoiceOffStays() {
        let defaults = UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!
        let store = PersistenceStore(userDefaults: defaults, phoneLanguage: "en")
        var chosen = store.loadSettings()
        chosen.silentMode = true
        chosen.quickGame = false
        store.saveSettings(chosen)
        let relaunched = PersistenceStore(userDefaults: defaults, phoneLanguage: "en").loadSettings()
        #expect(relaunched.silentMode)
        #expect(!relaunched.quickGame)
    }

    // WHY: a player who has voice on and plays relaxed must find the app as
    // they left it; the new defaults are for fresh installs only.
    @Test("a saved blob without the new keys keeps voice on and no countdown")
    func savedSettingsKeepTheirBehaviour() throws {
        var old = QuizSettings.default
        old.silentMode = false
        old.quickGame = false
        var json = try #require(JSONSerialization.jsonObject(with: JSONEncoder().encode(old)) as? [String: Any])
        json.removeValue(forKey: "silentMode")
        json.removeValue(forKey: "quickGame")
        let decoded = try JSONDecoder().decode(QuizSettings.self, from: JSONSerialization.data(withJSONObject: json))
        #expect(!decoded.silentMode)
        #expect(!decoded.quickGame)
    }

    @Test("what a returning player chose survives the next launch")
    func choicesPersist() {
        let defaults = UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!
        let store = PersistenceStore(userDefaults: defaults, phoneLanguage: "en")
        var chosen = store.loadSettings()
        chosen.silentMode = false
        chosen.quickGame = false
        chosen.thinkingTime = 20
        store.saveSettings(chosen)
        let relaunched = PersistenceStore(userDefaults: defaults, phoneLanguage: "en").loadSettings()
        #expect(!relaunched.silentMode)
        #expect(!relaunched.quickGame)
        #expect(relaunched.thinkingTime == 20)
    }

    @Test("the tiles' attention is spent once a tile is touched, for good")
    func attentionSpent() {
        let defaults = UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!
        let store = PersistenceStore(userDefaults: defaults, phoneLanguage: "en")
        #expect(!store.homeTilesTouched)
        store.markHomeTilesTouched()
        #expect(PersistenceStore(userDefaults: defaults, phoneLanguage: "en").homeTilesTouched)
    }
}

@Suite("#257.3 Home setup: tiles and rows")
@MainActor
struct HomeSetupBehaviourTests {
    private func makeViewModel(
        store: MockPersistenceStore = MockPersistenceStore(),
        analytics: MockAnalyticsClient = MockAnalyticsClient()
    ) -> QuizViewModel {
        QuizViewModel(
            networkService: Fixtures.makeFullMockNetwork { $0.stubbedFamilyTopics = FamilyModeFixtures.topics },
            audioService: MockAudioService(),
            persistenceStore: store,
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock()),
            analytics: analytics
        )
    }

    private func ids(_ view: some View) async throws -> Set<String> {
        var found: Set<String> = []
        let all = ["home.tile.voice", "home.tile.timed", "home.kids", "home-categories-menu", "home.difficulty", "home.time",
                   "home.volume", "home.band.menu", "home.topic.menu", "home.allSettings", "home.questions.menu",
                   "home-language-menu", "home-answer-reveal-menu", "home.startQuiz"]
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            for id in all where (try? tree.find(viewWithAccessibilityIdentifier: id)) != nil { found.insert(id) }
        }
        return found
    }

    // WHY: turning Voice on must behave as the audio mode did: the same setting and the same event.
    @Test("the Voice tile writes silent mode and reports it as before")
    func voiceTile() {
        let analytics = MockAnalyticsClient()
        let vm = makeViewModel(analytics: analytics)
        vm.settings.silentMode = true
        vm.setHomeVoice(true)
        #expect(!vm.settings.silentMode)
        vm.setHomeVoice(false)
        #expect(vm.settings.silentMode)
        #expect(analytics.events == [.silentModeChanged(enabled: false), .silentModeChanged(enabled: true)])
    }

    @Test("the Timed tile writes the quick game and nothing else")
    func timedTile() {
        let analytics = MockAnalyticsClient()
        let vm = makeViewModel(analytics: analytics)
        vm.settings.quickGame = false
        vm.settings.thinkingTime = QuizSettings.unlimitedThinkingTime
        vm.setHomeTimed(true)
        #expect(vm.settings.quickGame)
        #expect(vm.homeTimeSeconds == QuizSettings.defaultThinkingTime)
        vm.setHomeTimed(false)
        #expect(vm.homeTimeSeconds == nil)
        #expect(analytics.events == [.quickGameChanged(enabled: true), .quickGameChanged(enabled: false)])
    }

    // WHY: a player who chose "No limit" for voice games loses it silently
    // if a curious tap on Timed rewrites it, and then gets a 10 s auto-mic.
    @Test("Timed on then off keeps a saved No limit")
    func timedToggleKeepsNoLimit() {
        let vm = makeViewModel()
        vm.settings.quickGame = false
        vm.settings.thinkingTime = QuizSettings.unlimitedThinkingTime
        vm.setHomeTimed(true)
        vm.setHomeTimed(false)
        #expect(vm.settings.thinkingTime == QuizSettings.unlimitedThinkingTime)
    }

    // WHY: with Timed on, the time row must show a selected preset and the
    // tile must name a number, never "No countdown", even when the saved
    // value is No limit (old sheet, Settings > Thinking time).
    @Test("Timed on with a saved No limit selects the default preset and the tile names it")
    func timedWithNoLimitShowsDefault() async throws {
        let vm = makeViewModel()
        vm.settings.quickGame = true
        vm.settings.silentMode = false
        vm.settings.thinkingTime = QuizSettings.unlimitedThinkingTime
        #expect(vm.timedThinkingSeconds == QuizSettings.defaultThinkingTime)
        #expect(vm.homeTimeSeconds == QuizSettings.defaultThinkingTime)
        #expect(QuizViewModel.homeTimeOptions.contains(vm.timedThinkingSeconds), "the row has a selected segment")
        #expect(vm.settings.thinkingTime == QuizSettings.unlimitedThinkingTime, "the saved value is untouched")
        let view = HomeView(viewModel: vm)
        var sawNoCountdown = true
        try await ViewHosting.host(view) {
            sawNoCountdown = (try? view.inspect().find(text: "No countdown")) != nil
        }
        #expect(!sawNoCountdown, "the Timed tile never reads No countdown while Timed is on")
    }

    // WHY: a timed game must really run a countdown, not the saved No limit.
    @Test("a timed game with a saved No limit thinks for the default preset; untimed keeps No limit")
    func timedGameUsesDefaultPreset() {
        let vm = makeViewModel()
        vm.settings.thinkingTime = QuizSettings.unlimitedThinkingTime
        vm.settings.quickGame = true
        #expect(vm.thinkWindowSeconds == QuizSettings.defaultThinkingTime)
        vm.settings.quickGame = false
        #expect(vm.thinkWindowSeconds == QuizSettings.unlimitedThinkingTime)
    }

    @Test("a countdown the player picked is kept when Timed is switched on")
    func timedKeepsPickedSeconds() {
        let vm = makeViewModel()
        vm.settings.quickGame = false
        vm.settings.thinkingTime = 20
        vm.setHomeTimed(true)
        #expect(vm.settings.thinkingTime == 20)
        #expect(QuizViewModel.homeTimeOptions == [5, 10, 20, 30])
    }

    // WHY: the rows slide in only for the tile that needs them.
    @Test("the countdown row follows Timed, the volume row follows Voice")
    func rowsFollowTiles() async throws {
        let vm = makeViewModel()
        vm.settings.quickGame = false
        vm.settings.silentMode = true
        let off = try await ids(HomeView(viewModel: vm))
        #expect(!off.contains("home.time") && !off.contains("home.volume"))
        #expect(off.isSuperset(of: ["home.tile.voice", "home.tile.timed", "home-categories-menu", "home.difficulty"]))

        vm.settings.quickGame = true
        vm.settings.silentMode = false
        let on = try await ids(HomeView(viewModel: vm))
        #expect(on.contains("home.time") && on.contains("home.volume"))
    }

    // WHY: with kids the age and the topic set the round; a difficulty row
    // there would set nothing, but the countdown still applies (founder 2026-12-02).
    @Test("with kids: age and topic replace category and difficulty; the countdown stays")
    func kidsRows() async throws {
        let store = MockPersistenceStore()
        store.familySettings = FamilySettings(isOn: true, band: .kids7to9)
        let vm = makeViewModel(store: store)
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        vm.settings.quickGame = true
        vm.settings.silentMode = false
        // Home asks the server's switch for the topics, so it needs the family config on.
        let config = AppConfigStore(
            fetch: { RemoteAppConfig(minVersionAppStore: nil, minVersionTestflight: nil, ordersEnabled: true, notice: nil, familyModeEnabled: true) },
            defaults: UserDefaults(suiteName: "home-setup-\(UUID().uuidString)")!,
            isAppStoreBuild: false,
            sendsTestFlightChannel: true,
            storefront: { nil }
        )
        await config.refresh()
        let found = try await ids(HomeView(viewModel: vm, appConfig: config))
        #expect(found.isSuperset(of: ["home.kids", "home.band.menu", "home.topic.menu", "home.time"]))
        #expect(found.isDisjoint(with: ["home-categories-menu", "home.difficulty"]))
    }

    // WHY: the founder saw no kids row on the default Home. The row must show
    // whenever the family topics are listed (server flag on), with kids OFF
    // too: it is the switch that turns kids on.
    @Test("the With kids switch is on Home while kids is off, once the family topics are listed")
    func kidsSwitchVisibleWhenOff() async throws {
        let vm = makeViewModel()
        #expect(!vm.isFamilyModeAvailable)
        let hidden = try await ids(HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}))
        #expect(!hidden.contains("home.kids"), "no family topics (flag off) = no switch")

        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        #expect(!vm.isFamilyModeOn)
        let shown = try await ids(HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}))
        #expect(shown.contains("home.kids"), "the switch shows with kids off")
        #expect(shown.contains("home-categories-menu") && shown.contains("home.difficulty"), "kids off = the classic rows")
    }

    // WHY (founder 2026-12-10): Timed always offers its time, with Voice off
    // too; the tile and the game then run on the chosen seconds.
    @Test("Timed with Voice off still shows the seconds row, and the tile shows the number")
    func silentTimedHasSeconds() async throws {
        let vm = makeViewModel()
        vm.settings.quickGame = true
        vm.settings.silentMode = true
        vm.settings.thinkingTime = 20
        #expect(vm.homeShowsTimeRow)
        #expect(vm.homeTimeSeconds == 20)
        let silent = try await ids(HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}))
        #expect(silent.contains("home.time"), "the time row is missing with Voice off")

        vm.settings.silentMode = false
        #expect(vm.homeShowsTimeRow)
        #expect(vm.homeTimeSeconds == 20)
        let voiced = try await ids(HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}))
        #expect(voiced.contains("home.time"))

        vm.settings.quickGame = false
        #expect(!vm.homeShowsTimeRow && vm.homeTimeSeconds == nil)
        let relaxed = try await ids(HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}))
        #expect(!relaxed.contains("home.time"))
    }

    // WHY: "3 selected" told nothing; the row names the picks.
    @Test("the category row names the first two picks, then +N")
    func categoryRowNames() {
        var s = QuizSettings.default
        s.categories = []
        #expect(s.homeCategoryValue() == s.categoryDisplayName())
        s.categories = ["history"]
        #expect(s.homeCategoryValue() == s.categoryDisplayName())
        func name(_ id: String) -> String { var t = s; t.categories = [id]; return t.categoryDisplayName() }
        s.categories = ["history", "sports"]
        #expect(s.homeCategoryValue() == "\(name("history")), \(name("sports"))")
        s.categories = ["history", "sports", "geography-world", "entertainment"]
        #expect(s.homeCategoryValue() == "\(name("history")), \(name("sports")) +2")
    }

    @Test("the With kids switch asks the age first when none is saved")
    func kidsSwitchAsksAge() async {
        let analytics = MockAnalyticsClient()
        let vm = makeViewModel(analytics: analytics)
        await vm.refreshFamilyTopics(enabled: true, language: "sk")
        vm.setFamilyMode(true)
        #expect(vm.showingFamilyBandSheet)
        #expect(!vm.isFamilyModeOn)
        vm.selectFamilyBand(.kids7to9)
        #expect(vm.isFamilyModeOn)
        #expect(analytics.events.contains(.familyModeChanged(enabled: true)))
    }

    // WHY: every control of the closed "How you play" sheet is still on Home.
    @Test("All quiz settings holds question count, language and when to show answers")
    func allGameSettings() async throws {
        let vm = makeViewModel()
        let closed = HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {})
        try await ViewHosting.host(closed) {
            #expect(throws: (any Error).self) { try closed.inspect().find(viewWithAccessibilityIdentifier: "home-language-menu") }
            #expect(throws: Never.self) { try closed.inspect().find(viewWithAccessibilityIdentifier: "home.allSettings") }
        }
        let view = HomeSetupSection(viewModel: vm, tilesTouched: .constant(true), openCategories: {}, startsExpanded: true)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            for id in ["home.questions.menu", "home-language-menu", "home-answer-reveal-menu"] {
                #expect(throws: Never.self) { try tree.find(viewWithAccessibilityIdentifier: id) }
            }
            try tree.find(viewWithAccessibilityIdentifier: "home.language.en").button().tap()
            #expect(vm.settings.language == "en")
            try tree.find(viewWithAccessibilityIdentifier: "home.questions.15").button().tap()
            #expect(vm.settings.numberOfQuestions == 15)
            try tree.find(viewWithAccessibilityIdentifier: "home.answerReveal.end_of_set").button().tap()
            #expect(vm.settings.answerRevealMode == .endOfSet)
        }
    }

    // WHY (founder 2026-12-10, TestFlight 1.4 build 97): the daily challenge sat
    // below the fold and nobody saw it. It belongs between the tiles and the
    // settings card whose first row is the category.
    @Test("the slot above the card (the daily challenge) comes after the tiles and before the settings card")
    func slotOrder() async throws {
        let view = HomeSetupSection(viewModel: makeViewModel(), tilesTouched: .constant(true), openCategories: {}) {
            Color.clear.accessibilityIdentifier("probe.aboveCard")
        }
        try await ViewHosting.host(view) {
            // Document order of every identified view.
            let order = try view.inspect().findAll(where: { (try? $0.accessibilityIdentifier()) != nil })
                .compactMap { try? $0.accessibilityIdentifier() }
            let tiles = try #require(order.firstIndex(of: "home.tile.timed"))
            let probe = try #require(order.firstIndex(of: "probe.aboveCard"))
            let card = try #require(order.firstIndex(of: "home-categories-menu"))
            #expect(tiles < probe && probe < card)
        }
    }

    @Test("the difficulty row changes the quiz settings")
    func difficultyRow() async throws {
        let vm = makeViewModel()
        vm.settings.difficulty = "random"
        let view = HomeView(viewModel: vm)
        try await ViewHosting.host(view) {
            let picker = try view.inspect().find(viewWithAccessibilityIdentifier: "home.difficulty").picker()
            try picker.select(value: "hard")
            #expect(vm.settings.difficulty == "hard")
        }
    }

    // WHY: a tile touch ends the attention animation for good.
    @Test("touching a tile writes the attention flag")
    func tileTouch() {
        let store = MockPersistenceStore()
        let vm = makeViewModel(store: store)
        #expect(!store.homeTilesTouched)
        vm.homeTileTouched()
        #expect(store.homeTilesTouched)
    }
}
