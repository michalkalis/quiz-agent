//
//  StartSetupGate.swift
//  Hangs
//
//  #253 — when the start setup comes before Home, reworked by the founder on
//  2026-12-02:
//  - The first launch: the setup IS the onboarding. It carries the AI
//    services disclosure (App Review 5.1.2(i), #209) and asks for the
//    microphone only when the player picks "Audio mode: on".
//  - Later: at most on the first open of a new calendar day, with the last
//    answers picked, never over a friend's quiz link, a game invite, a
//    running quiz or the car screen.
//  - Back-off: two skips in a row ask "Don't show this again?"; the same
//    answers twice in a row stop it by itself. The Home "How you play"
//    switch turns it back on.
//  - An install that finished the old onboarding but never saw the setup
//    gets it once in the returning form (`update`), never the first launch.
//

import Combine
import Foundation

@MainActor
final class StartSetupGate: ObservableObject {
    /// Why the setup came up, reported with `start_setup_shown`.
    enum Trigger: String {
        /// The first launch: the setup is the onboarding.
        case first
        /// Onboarded before #253 and never saw the setup.
        case update
        case newDay = "new_day"
        /// "Replay intro" in Settings.
        case manual
    }

    /// What the app is doing when the phone window comes to the front.
    struct Context {
        /// A friend's quiz link or a game invite is waiting to open.
        var opensLink = false
        /// The car screen is in front: the phone is not what the player looks at.
        var isCarPlayActive = false
        /// Home with nothing over it: no quiz, game together, paywall or order sheet.
        var isAtRest = true
    }

    @Published private(set) var isPresented = false
    @Published private(set) var trigger: Trigger?
    /// The second skip in a row waits for "Don't show this again?".
    @Published private(set) var asksNeverAgain = false
    /// Whether the setup still comes by itself (the Home switch).
    @Published private(set) var autoShows: Bool

    private let store: PersistenceStoreProtocol
    private let analytics: AnalyticsClient
    private let audio: AudioServiceProtocol
    private let consentDefaults: UserDefaults
    private let now: () -> Date
    private let calendar: Calendar
    private let isEnabled: Bool
    /// True from launch and after every trip to the background: an inactive
    /// blip (Control Center, a call banner) is not a return to the app.
    private var isReturning = true

    init(
        store: PersistenceStoreProtocol,
        analytics: AnalyticsClient,
        audio: AudioServiceProtocol,
        consentDefaults: UserDefaults = .standard,
        now: @escaping () -> Date = { .now },
        calendar: Calendar = .current,
        isEnabled: Bool = true
    ) {
        self.store = store
        self.analytics = analytics
        self.audio = audio
        self.consentDefaults = consentDefaults
        self.now = now
        self.calendar = calendar
        self.isEnabled = isEnabled
        autoShows = store.startSetupMemory.autoShows
    }

    /// The first launch's setup: nothing preselected, the disclosure shown.
    var isFirstLaunch: Bool { trigger == .first }

    /// The microphone was never asked for: "Audio mode: on" asks it.
    var asksMicrophone: Bool { audio.microphonePermissionStatus == .undetermined }

    /// The last "Who's playing?" answer; the settings cannot hold Multiplayer.
    var lastWho: StartSetupFlow.Who? {
        store.startSetupMemory.lastWho.flatMap(StartSetupFlow.Who.init(rawValue:))
    }

    /// Whether the setup is due, nil when it is not.
    static func trigger(
        hasOnboarded: Bool,
        memory: StartSetupMemory,
        completedAt: Date?,
        now: Date,
        calendar: Calendar
    ) -> Trigger? {
        guard hasOnboarded else { return .first }
        guard memory.autoShows else { return nil }
        guard let completedAt else { return .update }
        return calendar.isDate(completedAt, inSameDayAs: now) ? nil : .newDay
    }

    /// The phone window came to the front (launch or return).
    func windowBecameActive(_ context: Context) {
        guard isReturning else { return }
        isReturning = false
        present(context)
    }

    func windowEnteredBackground() {
        isReturning = true
    }

    /// "Replay intro" in Settings.
    func showAgain() {
        guard !isPresented else { return }
        show(.manual)
    }

    /// A friend's link or an invite opened over the setup: the link wins and
    /// the setup asks again on a later return. On the first launch the link
    /// waits until the disclosure was accepted (`SharedQuizInbox.mayOpen`).
    func linkOpened() {
        isPresented = false
        asksNeverAgain = false
        trigger = nil
    }

    func stepViewed(_ step: StartSetupFlow.Step) {
        analytics.track(.startSetupStepViewed(step: step), sessionId: nil)
    }

    /// The first launch's first question was left: the disclosure on it was
    /// accepted (#209, the same rule as the old microphone page's buttons).
    func disclosureAccepted() {
        guard isFirstLaunch, !AIProcessingConsent.hasConsented(defaults: consentDefaults) else { return }
        AIProcessingConsent.record(defaults: consentDefaults)
    }

    /// "Audio mode: on" with the microphone never asked for.
    func requestMicrophone() async -> Bool {
        let granted = await audio.requestMicrophonePermission()
        analytics.track(.micPermissionAsked(source: .setup, granted: granted), sessionId: nil)
        return granted
    }

    /// `preselected` = the answers the setup opened with; nil on the first launch.
    func complete(_ picks: StartSetupFlow.Picks, preselected: StartSetupFlow.Picks?) {
        let changed = preselected.map { $0 != picks }
        var memory = store.startSetupMemory
        memory.skipsInARow = 0
        memory.unchangedInARow = changed == false ? memory.unchangedInARow + 1 : 0
        memory.lastWho = picks.who.rawValue
        let knowsTheModes = memory.unchangedInARow >= 2 && memory.autoShows
        if knowsTheModes { memory.autoShows = false }
        store.setStartSetupMemory(memory)
        analytics.track(
            .startSetupCompleted(who: picks.who, pace: picks.pace, sound: picks.sound, changed: changed),
            sessionId: nil
        )
        if knowsTheModes {
            autoShows = false
            analytics.track(.startSetupAutoShowChanged(enabled: false, source: .sameChoices), sessionId: nil)
        }
        close()
    }

    /// "Skip" (founder 2026-12-02): the settings stay as they were. The second
    /// skip in a row on a later day asks "Don't show this again?" first.
    func skip(on step: StartSetupFlow.Step) {
        disclosureAccepted()
        var memory = store.startSetupMemory
        memory.skipsInARow += 1
        memory.unchangedInARow = 0
        store.setStartSetupMemory(memory)
        analytics.track(.startSetupSkipped(step: step), sessionId: nil)
        if memory.skipsInARow >= 2, memory.autoShows, !isFirstLaunch {
            asksNeverAgain = true
        } else {
            close()
        }
    }

    /// The answer to "Don't show this again?". "Not now" starts the count
    /// again, so it asks after two more skips at the earliest.
    func answerNeverAgain(_ neverAgain: Bool) {
        var memory = store.startSetupMemory
        memory.skipsInARow = 0
        store.setStartSetupMemory(memory)
        if neverAgain { setAutoShows(false, source: .neverAgain) }
        close()
    }

    /// The Home "How you play" switch, or the setup's own back-off.
    func setAutoShows(_ on: Bool, source: StartSetupAutoShowSource) {
        var memory = store.startSetupMemory
        guard memory.autoShows != on else { return }
        memory.autoShows = on
        if on {
            memory.skipsInARow = 0
            memory.unchangedInARow = 0
        }
        store.setStartSetupMemory(memory)
        autoShows = on
        analytics.track(.startSetupAutoShowChanged(enabled: on, source: source), sessionId: nil)
    }

    /// Finished or skipped: done for today; the first launch also ends the
    /// onboarding.
    private func close() {
        if isFirstLaunch { store.completeOnboarding() }
        store.setStartSetupCompletedAt(now())
        asksNeverAgain = false
        isPresented = false
        trigger = nil
    }

    private func present(_ context: Context) {
        guard isEnabled, !isPresented,
              let trigger = Self.trigger(
                  hasOnboarded: store.hasCompletedOnboarding,
                  memory: store.startSetupMemory,
                  completedAt: store.startSetupCompletedAt,
                  now: now(),
                  calendar: calendar
              )
        else { return }
        // The first launch's setup is the onboarding: it comes before any
        // link, which waits for its disclosure.
        if trigger != .first {
            guard !context.opensLink, !context.isCarPlayActive, context.isAtRest else { return }
        }
        show(trigger)
    }

    private func show(_ trigger: Trigger) {
        self.trigger = trigger
        isPresented = true
        analytics.track(.startSetupShown(trigger: trigger), sessionId: nil)
    }
}
