//
//  StartSetupGateTests.swift
//  HangsTests
//
//  #253 — when the start setup comes before Home (founder 2026-11-29/30). The
//  founder wants it at the start of each new time of playing, so the player
//  learns what the app can do, but never as a nag: two hours of play in a row
//  ask nothing, a short trip away asks nothing, and it must never stand
//  between the player and a friend's quiz link, a quiz in progress or the car.
//

import Foundation
@testable import Hangs
import Testing

@MainActor
private final class Clock {
    var now: Date
    init(_ now: Date) { self.now = now }
}

@MainActor
private struct Rig {
    let store = MockPersistenceStore()
    let analytics = MockAnalyticsClient()
    let clock: Clock
    let gate: StartSetupGate

    /// Noon in a fixed zone, so "a new day" is a calendar fact, not the host's.
    static let noon = Date(timeIntervalSince1970: 1_796_126_400) // 2026-12-01 12:00 UTC

    init(completedAt: Date? = nil, now: Date = Rig.noon) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        let clock = Clock(now)
        self.clock = clock
        if let completedAt { store.startSetupCompletedAt = completedAt }
        gate = StartSetupGate(store: store, analytics: analytics, now: { clock.now }, calendar: calendar)
    }

    /// The app went to the background, `away` passed, and it came back.
    func returnAfter(_ away: Duration, context: StartSetupGate.Context = .init()) {
        gate.windowEnteredBackground()
        clock.now = clock.now.addingTimeInterval(TimeInterval(away.components.seconds))
        gate.windowBecameActive(context)
    }

    var shownTriggers: [StartSetupGate.Trigger] {
        analytics.events.compactMap { if case let .startSetupShown(trigger) = $0 { trigger } else { nil } }
    }
}

@Suite("Start setup: when it comes")
@MainActor
struct StartSetupGateTests {
    // MARK: - First time

    // WHY: a fresh install meets the microphone onboarding first; the setup
    // must not cover it, and must follow right after it.
    @Test("fresh install: not over the onboarding, then right after it")
    func freshInstallAfterOnboarding() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init(isOnboardingShown: true))
        #expect(!rig.gate.isPresented)

        rig.gate.onboardingFinished(.init())
        #expect(rig.gate.isPresented)
        #expect(rig.shownTriggers == [.first])
    }

    // WHY: an install that already had the onboarding (an update to this
    // build) has never seen the setup: it comes at the next launch.
    @Test("never shown: it comes at launch")
    func neverShownComesAtLaunch() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init())
        #expect(rig.gate.isPresented)
    }

    // WHY: the picks are what Home starts with; finishing stores the time so
    // the next return measures from it, and the picks reach analytics.
    @Test("finishing hides it, records the time and the picks")
    func completeRecords() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init())
        let picks = StartSetupFlow.Picks(who: .thisPhone, pace: .fast, sound: .quiet)
        rig.gate.complete(picks)

        #expect(!rig.gate.isPresented)
        #expect(rig.store.startSetupCompletedAt == Rig.noon)
        #expect(rig.analytics.events.last == .startSetupCompleted(who: .thisPhone, pace: .fast, sound: .quiet))
    }

    // MARK: - Skip

    // WHY: the founder (2026-12-02) does not want the setup to annoy anyone:
    // "Skip" must close it for good on this time of playing, exactly like
    // finishing, and record which question the player gave up on, so the
    // data shows whether a step drives people away.
    @Test("skip on any question: hides it, counts as done, names the question", arguments: [
        StartSetupFlow.Step.who, .age, .pace, .sound,
    ])
    func skipRecords(step: StartSetupFlow.Step) {
        let rig = Rig()
        rig.gate.windowBecameActive(.init())
        #expect(rig.gate.isPresented)
        rig.gate.skip(on: step)

        #expect(!rig.gate.isPresented)
        #expect(rig.store.startSetupCompletedAt == Rig.noon)
        #expect(rig.analytics.events.last == .startSetupSkipped(step: step))
        #expect(!rig.analytics.events.contains { if case .startSetupCompleted = $0 { true } else { false } },
                "a skip is not a finish: the picks metric must not count it")
    }

    // WHY: a skipped setup that came back on the next short return would be
    // the very nag the skip exists to stop; it returns on the same rule as a
    // finished one (two hours away or a new day), no sooner.
    @Test("after a skip: a short return asks nothing, a new day asks again")
    func skipThenReturn() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init())
        rig.gate.skip(on: .who)

        rig.returnAfter(.seconds(30 * 60))
        #expect(!rig.gate.isPresented)

        rig.returnAfter(.seconds(24 * 3600))
        #expect(rig.gate.isPresented)
    }

    // MARK: - Two hours away

    // WHY: the founder's line is two hours away from the app; one minute less
    // is the same time of playing and must not ask again.
    @Test("away 1 h 59 min: nothing")
    func justUnderTwoHours() {
        let rig = Rig(completedAt: Rig.noon)
        rig.returnAfter(.seconds(2 * 3600 - 60))
        #expect(!rig.gate.isPresented)
    }

    @Test("away 2 h: it comes")
    func twoHours() {
        let rig = Rig(completedAt: Rig.noon)
        rig.returnAfter(.seconds(2 * 3600))
        #expect(rig.gate.isPresented)
        #expect(rig.shownTriggers == [.away])
    }

    // WHY: "two hours of play in a row: only at the start". Without a trip to
    // the background nothing counts, however long the player stays.
    @Test("hours of play in a row and an inactive blip: nothing")
    func playInARow() {
        let rig = Rig(completedAt: Rig.noon)
        rig.clock.now = Rig.noon.addingTimeInterval(3 * 3600)
        rig.gate.windowBecameActive(.init())
        #expect(!rig.gate.isPresented)
    }

    // WHY: the time away is measured from going to the background, also when
    // the app was closed in between (a cold launch after a long break).
    @Test("a cold launch measures from the last background of the previous run")
    func coldLaunchAfterBreak() {
        let rig = Rig(completedAt: Rig.noon)
        rig.store.lastBackgroundAt = Rig.noon.addingTimeInterval(60)
        rig.clock.now = Rig.noon.addingTimeInterval(60 + 2 * 3600)
        let relaunched = StartSetupGate(store: rig.store, analytics: rig.analytics, now: { rig.clock.now })
        relaunched.windowBecameActive(.init())
        #expect(relaunched.isPresented)
    }

    // MARK: - A new day

    // WHY: the first return on a new calendar day starts a new time of
    // playing, even after a short break across midnight.
    @Test("first return on a new day: it comes, also after a short break")
    func newDay() {
        let evening = Rig.noon.addingTimeInterval(11 * 3600 + 50 * 60) // 23:50
        let rig = Rig(completedAt: evening, now: evening)
        rig.returnAfter(.seconds(20 * 60)) // 00:10
        #expect(rig.gate.isPresented)
        #expect(rig.shownTriggers == [.newDay])
    }

    @Test("same day, short break: nothing")
    func sameDayShortBreak() {
        let rig = Rig(completedAt: Rig.noon)
        rig.returnAfter(.seconds(30 * 60))
        #expect(!rig.gate.isPresented)
    }

    // MARK: - Never in the way

    // WHY: a friend's quiz link opens its quiz at once (#232); a setup in
    // front of it would hide the quiz the player tapped for.
    @Test("a friend's link waiting: nothing, and a link over the setup closes it")
    func sharedLink() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init(opensLink: true))
        #expect(!rig.gate.isPresented)
        #expect(rig.shownTriggers.isEmpty)

        let later = Rig()
        later.gate.windowBecameActive(.init())
        later.gate.linkOpened()
        #expect(!later.gate.isPresented)
        #expect(later.store.startSetupCompletedAt == nil, "the setup asks again on a later return")
    }

    // WHY: in the car the phone is not what the player looks at; CarPlay
    // drives the same quiz and needs no setup on the phone.
    @Test("CarPlay in front: nothing")
    func carPlay() {
        let rig = Rig()
        rig.gate.windowBecameActive(.init(isCarPlayActive: true))
        #expect(!rig.gate.isPresented)
    }

    // WHY: a quiz left running (or a game together, a paywall) must not be
    // covered by questions about how to play.
    @Test("a quiz in progress: nothing")
    func notAtRest() {
        let rig = Rig(completedAt: Rig.noon)
        rig.returnAfter(.seconds(3 * 3600), context: .init(isAtRest: false))
        #expect(!rig.gate.isPresented)
    }

    // WHY: RS scenarios start from Home; the setup comes in UI tests only
    // when a scenario asks for it.
    @Test("switched off: never")
    func disabled() {
        let store = MockPersistenceStore()
        let gate = StartSetupGate(store: store, analytics: MockAnalyticsClient(), isEnabled: false)
        gate.windowBecameActive(.init())
        #expect(!gate.isPresented)
    }
}
