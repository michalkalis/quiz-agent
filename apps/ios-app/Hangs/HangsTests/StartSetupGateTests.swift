//
//  StartSetupGateTests.swift
//  HangsTests
//
//  #253 — when the start setup comes (founder 2026-12-02). The first launch's
//  setup is the onboarding and carries the AI services disclosure; later it
//  comes at most on the first open of a new day, backs off when skipped or
//  answered the same way, and never stands between the player and a
//  friend's quiz link, an invite, a running quiz or the car.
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
    let audio = MockAudioService()
    let consent: UserDefaults
    let clock: Clock
    let gate: StartSetupGate

    /// Noon in a fixed zone, so "a new day" is a calendar fact, not the host's.
    static let noon = Date(timeIntervalSince1970: 1_796_126_400) // 2026-12-01 12:00 UTC
    static let classic = StartSetupFlow.Picks(who: .thisPhone, pace: .fast, sound: .quiet)

    init(onboarded: Bool = true, completedAt: Date? = nil, memory: StartSetupMemory = .init()) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        let clock = Clock(Rig.noon)
        self.clock = clock
        consent = UserDefaults(suiteName: "StartSetupGateTests.\(UUID().uuidString)")!
        store.hasCompletedOnboarding = onboarded
        store.startSetupCompletedAt = completedAt
        store.startSetupMemory = memory
        gate = StartSetupGate(
            store: store, analytics: analytics, audio: audio, consentDefaults: consent,
            now: { clock.now }, calendar: calendar
        )
    }

    /// The app went to the background, `away` passed, and it came back.
    func returnAfter(_ away: Duration, context: StartSetupGate.Context = .init()) {
        gate.windowEnteredBackground()
        clock.now = clock.now.addingTimeInterval(TimeInterval(away.components.seconds))
        gate.windowBecameActive(context)
    }

    func nextDay() { returnAfter(.seconds(24 * 3600)) }

    var shownTriggers: [StartSetupGate.Trigger] {
        analytics.events.compactMap { if case let .startSetupShown(trigger) = $0 { trigger } else { nil } }
    }

    var autoShowChanges: [AnalyticsEvent] {
        analytics.events.filter { if case .startSetupAutoShowChanged = $0 { true } else { false } }
    }
}

@Suite("Start setup: when it comes")
@MainActor
struct StartSetupGateTests {
    // MARK: - First launch: the setup is the onboarding

    // WHY: a new player must never see one onboarding followed by another;
    // the setup comes first, with nothing preselected and the disclosure.
    @Test("fresh install: the setup is the first screen, as the first launch")
    func firstLaunch() {
        let rig = Rig(onboarded: false)
        rig.gate.windowBecameActive(.init())
        #expect(rig.gate.isPresented)
        #expect(rig.gate.isFirstLaunch)
        #expect(rig.shownTriggers == [.first])
    }

    // WHY (App Review 5.1.2(i), #209): consent is leaving the screen that
    // names the AI services, never merely seeing it; and a link waiting on a
    // first launch still gets the setup, because the link needs that consent.
    @Test("first launch: consent only once the disclosure is left; a waiting link does not skip it")
    func firstLaunchConsent() {
        let rig = Rig(onboarded: false)
        rig.gate.windowBecameActive(.init(opensLink: true))
        #expect(rig.gate.isPresented, "the first launch's setup comes before a link")
        #expect(!AIProcessingConsent.hasConsented(defaults: rig.consent), "seeing is not consenting")

        rig.gate.disclosureAccepted()
        #expect(AIProcessingConsent.hasConsented(defaults: rig.consent))
    }

    // WHY: finishing the first launch ends the onboarding for good; the
    // next cold launch must land on Home, and "changed" has no meaning yet.
    @Test("first launch finished: onboarding done, done for today, no 'changed'")
    func firstLaunchFinish() {
        let rig = Rig(onboarded: false)
        rig.gate.windowBecameActive(.init())
        rig.gate.disclosureAccepted()
        rig.gate.complete(Rig.classic, preselected: nil)

        #expect(!rig.gate.isPresented)
        #expect(rig.store.hasCompletedOnboarding)
        #expect(rig.store.startSetupCompletedAt == Rig.noon)
        #expect(rig.analytics.events.last == .startSetupCompleted(who: .thisPhone, pace: .fast, sound: .quiet, changed: nil))

        rig.returnAfter(.seconds(30 * 60))
        #expect(!rig.gate.isPresented, "never again right after the first launch")
    }

    // WHY: Skip on the first launch is "continuing" past the disclosure, as
    // "Maybe later" was on the old microphone page; it must not ask "Don't
    // show this again?" after a single skip.
    @Test("first launch skipped: consent, onboarding done, no never-again question")
    func firstLaunchSkip() {
        let rig = Rig(onboarded: false)
        rig.gate.windowBecameActive(.init())
        rig.gate.skip(on: .who)

        #expect(!rig.gate.isPresented)
        #expect(!rig.gate.asksNeverAgain)
        #expect(rig.store.hasCompletedOnboarding)
        #expect(AIProcessingConsent.hasConsented(defaults: rig.consent))
        #expect(rig.analytics.events.last == .startSetupSkipped(step: .who))
    }

    // MARK: - Update migration

    // WHY: an update must not hand an existing player a fresh first launch.
    // One who finished the setup gets nothing new today; one from before the
    // setup existed gets it once in the returning form (no disclosure: they
    // consented on the old onboarding).
    @Test("update: setup done before → nothing today; never seen → once as 'update', not first launch")
    func updateMigration() {
        let done = Rig(onboarded: true, completedAt: Rig.noon)
        done.gate.windowBecameActive(.init())
        #expect(!done.gate.isPresented)

        let old = Rig(onboarded: true, completedAt: nil)
        old.gate.windowBecameActive(.init())
        #expect(old.gate.isPresented)
        #expect(!old.gate.isFirstLaunch)
        #expect(old.shownTriggers == [.update])
        old.gate.skip(on: .who)
        old.returnAfter(.seconds(30 * 60))
        #expect(!old.gate.isPresented)
    }

    // MARK: - New day only

    // WHY: the founder dropped the two-hour rule; one setup a day at most.
    @Test("same day: nothing even after hours away; the first open of a new day: it comes")
    func newDayOnly() {
        let rig = Rig(completedAt: Rig.noon)
        rig.returnAfter(.seconds(3 * 3600))
        #expect(!rig.gate.isPresented)
        rig.returnAfter(.seconds(12 * 3600))
        #expect(rig.gate.isPresented)
        #expect(rig.shownTriggers == [.newDay])
    }

    // MARK: - Skip and "Don't show this again?"

    // WHY: two skips in a row say the setup is in the way; the player is
    // asked once, natively, and "yes" ends it for good.
    @Test("second skip in a row asks; yes turns it off for good")
    func twoSkipsNeverAgain() {
        let rig = Rig(completedAt: Rig.noon.addingTimeInterval(-86400))
        rig.gate.windowBecameActive(.init())
        rig.gate.skip(on: .who)
        #expect(!rig.gate.isPresented && !rig.gate.asksNeverAgain, "one skip only closes it")

        rig.nextDay()
        rig.gate.skip(on: .pace)
        #expect(rig.gate.asksNeverAgain)
        #expect(rig.gate.isPresented, "the question stands over the setup until answered")

        rig.gate.answerNeverAgain(true)
        #expect(!rig.gate.isPresented)
        #expect(!rig.gate.autoShows)
        #expect(rig.autoShowChanges == [.startSetupAutoShowChanged(enabled: false, source: .neverAgain)])
        rig.nextDay()
        #expect(!rig.gate.isPresented)
    }

    // WHY: "Not now" must not be a hidden "never": it keeps coming, and asks
    // again only after two more skips in a row.
    @Test("not now: it keeps coming, the count starts again")
    func notNow() {
        let rig = Rig(completedAt: Rig.noon, memory: .init(skipsInARow: 1))
        rig.nextDay()
        rig.gate.skip(on: .who)
        rig.gate.answerNeverAgain(false)
        #expect(!rig.gate.isPresented)
        #expect(rig.gate.autoShows)
        #expect(rig.store.startSetupMemory.skipsInARow == 0)

        rig.nextDay()
        #expect(rig.gate.isPresented)
        rig.gate.skip(on: .who)
        #expect(!rig.gate.asksNeverAgain, "one skip after 'Not now' does not ask yet")
    }

    // WHY: a finish between two skips breaks "in a row".
    @Test("a finish resets the skips")
    func finishResetsSkips() {
        let rig = Rig(completedAt: Rig.noon, memory: .init(skipsInARow: 1))
        rig.nextDay()
        rig.gate.complete(Rig.classic, preselected: Rig.classic)
        #expect(rig.store.startSetupMemory.skipsInARow == 0)
    }

    // MARK: - The same answers twice in a row

    // WHY (founder): "once they have picked one option, maybe they really
    // want to play only that" — the same answers twice in a row stop it.
    @Test("unchanged twice in a row: stops by itself; a change in between resets")
    func sameChoicesStop() {
        let rig = Rig(completedAt: Rig.noon)
        let other = StartSetupFlow.Picks(who: .thisPhone, pace: .explained, sound: .quiet)

        rig.nextDay()
        rig.gate.complete(Rig.classic, preselected: Rig.classic)
        #expect(rig.analytics.events.last == .startSetupCompleted(who: .thisPhone, pace: .fast, sound: .quiet, changed: false))
        rig.nextDay()
        rig.gate.complete(other, preselected: Rig.classic)
        #expect(rig.store.startSetupMemory.unchangedInARow == 0, "a change starts the count again")
        rig.nextDay()
        rig.gate.complete(other, preselected: other)
        #expect(rig.gate.autoShows)
        rig.nextDay()
        rig.gate.complete(other, preselected: other)
        #expect(!rig.gate.autoShows)
        #expect(rig.autoShowChanges == [.startSetupAutoShowChanged(enabled: false, source: .sameChoices)])
        rig.nextDay()
        #expect(!rig.gate.isPresented)
    }

    // MARK: - The Home switch

    // WHY: "never show again" may only come back through the switch, and the
    // switch must bring it back on the next new day with fresh counts.
    @Test("the switch: off stops it, on brings it back the next day")
    func homeSwitch() {
        let rig = Rig(completedAt: Rig.noon, memory: .init(autoShows: false, skipsInARow: 1, unchangedInARow: 2))
        rig.nextDay()
        #expect(!rig.gate.isPresented)

        rig.gate.setAutoShows(true, source: .homeSwitch)
        #expect(rig.gate.autoShows)
        #expect(rig.store.startSetupMemory == StartSetupMemory())
        rig.nextDay()
        #expect(rig.gate.isPresented)

        rig.gate.setAutoShows(false, source: .homeSwitch)
        #expect(rig.autoShowChanges == [
            .startSetupAutoShowChanged(enabled: true, source: .homeSwitch),
            .startSetupAutoShowChanged(enabled: false, source: .homeSwitch),
        ])
    }

    // MARK: - The microphone, asked lazily

    // WHY: the first launch no longer asks; the setup asks only when "Audio
    // mode: on" is picked, and the answer is measured.
    @Test("microphone: asked only while undetermined; the answer is reported")
    func microphone() async {
        let rig = Rig(onboarded: false)
        rig.audio.micPermissionStatus = .undetermined
        rig.audio.micPermissionResult = false
        #expect(rig.gate.asksMicrophone)

        let granted = await rig.gate.requestMicrophone()
        #expect(!granted)
        #expect(!rig.gate.asksMicrophone, "a refused mic is not asked again by the setup")
        #expect(rig.analytics.events.last == .micPermissionAsked(source: .setup, granted: false))
    }

    // MARK: - Never in the way

    // WHY: a friend's quiz link or invite opens its game at once (#232); a
    // setup in front of it would hide what the player tapped for.
    @Test("returning: a link waiting → nothing; a link over the setup closes it")
    func sharedLink() {
        let rig = Rig(completedAt: Rig.noon)
        rig.gate.windowEnteredBackground()
        rig.clock.now = rig.clock.now.addingTimeInterval(86400)
        rig.gate.windowBecameActive(.init(opensLink: true))
        #expect(!rig.gate.isPresented)

        rig.nextDay()
        #expect(rig.gate.isPresented)
        rig.gate.linkOpened()
        #expect(!rig.gate.isPresented)
        #expect(rig.store.startSetupCompletedAt == Rig.noon, "the setup asks again on a later return")
    }

    // WHY: in the car the phone is not what the player looks at, and a quiz
    // left running must not be covered by questions about how to play.
    @Test("returning: CarPlay in front or a quiz in progress → nothing")
    func carPlayAndRunningQuiz() {
        let car = Rig(completedAt: Rig.noon.addingTimeInterval(-86400))
        car.gate.windowBecameActive(.init(isCarPlayActive: true))
        #expect(!car.gate.isPresented)

        let quiz = Rig(completedAt: Rig.noon.addingTimeInterval(-86400))
        quiz.gate.windowBecameActive(.init(isAtRest: false))
        #expect(!quiz.gate.isPresented)
    }

    // WHY: RS scenarios start from Home; the setup comes in UI tests only
    // when a scenario asks for it.
    @Test("switched off: never")
    func disabled() {
        let store = MockPersistenceStore()
        let gate = StartSetupGate(store: store, analytics: MockAnalyticsClient(), audio: MockAudioService(), isEnabled: false)
        gate.windowBecameActive(.init())
        #expect(!gate.isPresented)
    }
}
