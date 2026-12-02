//
//  StartSetupGate.swift
//  Hangs
//
//  #253 — when the start setup comes before Home (founder 2026-11-29/30): the
//  first time, after two hours or more away from the app (counted from going
//  to the background), and on the first return on a new calendar day since it
//  was last finished. Two hours of play in a row ask nothing: only a return
//  from the background or a launch counts. Never over a friend's quiz link, a
//  game invite, a running quiz or the car screen, and on a first launch only
//  after the microphone onboarding.
//

import Combine
import Foundation

@MainActor
final class StartSetupGate: ObservableObject {
    /// Why the setup came up, reported with `start_setup_shown`.
    enum Trigger: String {
        case first
        case away
        case newDay = "new_day"
    }

    /// What the app is doing when the phone window comes to the front.
    struct Context {
        var isOnboardingShown = false
        /// A friend's quiz link or a game invite is waiting to open.
        var opensLink = false
        /// The car screen is in front: the phone is not what the player looks at.
        var isCarPlayActive = false
        /// Home with nothing over it: no quiz, game together, paywall or order sheet.
        var isAtRest = true
    }

    static let awayThreshold: TimeInterval = 2 * 60 * 60

    @Published private(set) var isPresented = false

    private let store: PersistenceStoreProtocol
    private let analytics: AnalyticsClient
    private let now: () -> Date
    private let calendar: Calendar
    private let isEnabled: Bool
    /// True from launch and after every trip to the background: an inactive
    /// blip (Control Center, a call banner) is not a return to the app.
    private var isReturning = true

    init(
        store: PersistenceStoreProtocol,
        analytics: AnalyticsClient,
        now: @escaping () -> Date = { .now },
        calendar: Calendar = .current,
        isEnabled: Bool = true
    ) {
        self.store = store
        self.analytics = analytics
        self.now = now
        self.calendar = calendar
        self.isEnabled = isEnabled
    }

    /// Whether the setup is due, nil when it is not.
    static func trigger(completedAt: Date?, backgroundAt: Date?, now: Date, calendar: Calendar) -> Trigger? {
        guard let completedAt else { return .first }
        if let backgroundAt, now.timeIntervalSince(backgroundAt) >= awayThreshold { return .away }
        if !calendar.isDate(completedAt, inSameDayAs: now) { return .newDay }
        return nil
    }

    /// The phone window came to the front (launch or return).
    func windowBecameActive(_ context: Context) {
        guard isReturning else { return }
        isReturning = false
        let backgroundAt = store.lastBackgroundAt
        store.setLastBackgroundAt(nil)
        present(context, backgroundAt: backgroundAt)
    }

    func windowEnteredBackground() {
        isReturning = true
        store.setLastBackgroundAt(now())
    }

    /// The first launch's onboarding finished: the setup follows it.
    func onboardingFinished(_ context: Context) {
        present(context, backgroundAt: nil)
    }

    /// A friend's link or an invite opened over the setup: the link wins and
    /// the setup asks again on a later return.
    func linkOpened() {
        isPresented = false
    }

    func complete(_ picks: StartSetupFlow.Picks) {
        isPresented = false
        store.setStartSetupCompletedAt(now())
        analytics.track(.startSetupCompleted(who: picks.who, pace: picks.pace, sound: picks.sound), sessionId: nil)
    }

    /// "Skip" (founder 2026-12-02): the setup closes and counts as done, so
    /// it returns on the same rule as after finishing it; the settings stay
    /// as they were, which on a fresh install are the app's defaults.
    func skip(on step: StartSetupFlow.Step) {
        isPresented = false
        store.setStartSetupCompletedAt(now())
        analytics.track(.startSetupSkipped(step: step), sessionId: nil)
    }

    private func present(_ context: Context, backgroundAt: Date?) {
        guard isEnabled, !isPresented, !context.isOnboardingShown, !context.opensLink,
              !context.isCarPlayActive, context.isAtRest,
              let trigger = Self.trigger(
                  completedAt: store.startSetupCompletedAt, backgroundAt: backgroundAt, now: now(), calendar: calendar
              )
        else { return }
        isPresented = true
        analytics.track(.startSetupShown(trigger: trigger), sessionId: nil)
    }
}
