//
//  AnswerConfirmationCountdownTests.swift
//  HangsTests
//
//  #260 (tester feedback 2026-12-13): the auto-confirm wait is short (3 s since #263) and
//  nothing counts down on the sheet — the draining fill and the "Ns" chip of
//  #108B are gone, because a number ticking toward a three-second deadline is
//  noise, not a chance to act. The Again button stays usable for the whole
//  window and locks only when the submit is firing. Presence-level assertions
//  only (Verification Altitude, #57).
//

@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("AnswerConfirmationView CTA Countdown Tests")
@MainActor
struct AnswerConfirmationCountdownTests {
    private func makeView(countdown: Int, enabled: Bool) -> AnswerConfirmationView {
        AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Paris"),
            autoConfirmCountdown: countdown,
            autoConfirmEnabled: enabled,
            onConfirm: {},
            onReRecord: {}
        )
    }

    /// WHY: testers found the wait annoying; a seconds chip or draining fill
    /// would still announce "you are waiting". The Confirm CTA is plain at any
    /// window state (its spoken label no longer names seconds either).
    @Test("An armed auto-confirm window shows no countdown on the Confirm CTA")
    func armedWindowShowsNoCountdown() throws {
        let tree = try makeView(countdown: Config.autoConfirmDelaySecs, enabled: true).inspect()
        #expect(throws: (any Error).self) { try tree.find(text: "1s") }
        #expect(throws: Never.self) { try tree.find(text: "Confirm") }
    }

    /// WHY: while the window is running the driver may still say or tap "Again";
    /// locking the button then would defeat the point of waiting at all.
    @Test("Again stays usable for the whole running window")
    func reRecordUsableWhileWindowRuns() throws {
        let tree = try makeView(countdown: Config.autoConfirmDelaySecs, enabled: true).inspect()
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.reRecord").isDisabled() == false)
    }

    @Test("Disabled auto-confirm renders a plain Confirm CTA")
    func disabledAutoConfirmPlainCTA() throws {
        let tree = try makeView(countdown: 0, enabled: false).inspect()
        #expect(throws: Never.self) { try tree.find(text: "Confirm") }
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.reRecord").isDisabled() == false)
    }

    /// WHY (#171 Track B): an empty field is now a legal answer — "no answer" —
    /// and Confirm is the only way off the sheet that reaches a result. Leaving
    /// it disabled (as it was, to stop confirmAnswer eating the answer) would
    /// strand a driver whose recording captured nothing.
    @Test("Empty answer keeps Confirm tappable and names the no-answer state")
    func emptyAnswerKeepsConfirmEnabled() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant(""),
            autoConfirmCountdown: Config.autoConfirmDelaySecs,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {}
        )
        let tree = try view.inspect()
        #expect(throws: Never.self) { try tree.find(text: "Nothing heard") }
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.confirm").isDisabled() == false)
    }

    /// WHY (#171 Track D, kept through #173): "paused" has to be READABLE. A
    /// vanished countdown chip alone reads as "auto-confirm is off", not "the
    /// quiz is waiting for me" — the badge is what tells the driver nothing will
    /// happen until they act. The way back OUT is no longer on this sheet: #173
    /// decision 4 moved pause/resume to the quiz toolbar, so the sheet must
    /// report the state and offer no pause control of its own.
    @Test("A paused sheet names the state and hosts no pause control of its own")
    func pausedSheetShowsBadgeAndNoPauseControl() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Paris"),
            // The presenter zeroes the countdown when it cancels auto-confirm,
            // so a paused sheet can never render a chip that is not ticking.
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {},
            isPaused: true
        )
        let tree = try view.inspect()
        #expect(throws: Never.self) { try tree.find(text: "PAUSED") }
        // #173: neither label may appear here — the toolbar owns both.
        #expect(throws: (any Error).self) { try tree.find(text: "Continue") }
        #expect(throws: (any Error).self) { try tree.find(text: "Pause") }
        #expect(throws: (any Error).self) {
            try tree.find(viewWithAccessibilityIdentifier: "confirmation.pause")
        }
        // Confirm stays plain and tappable — confirming IS resuming.
        #expect(throws: Never.self) { try tree.find(text: "Confirm") }
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.confirm").isDisabled() == false)
    }

    /// WHY (#171 Track D review): the re-record lock exists for the instant the
    /// auto-confirm window RUNS OUT and the submit fires — not for a pause,
    /// which zeroes the same countdown with nothing in flight. Locking it there
    /// left a paused sheet with Confirm as its only exit, contradicting the
    /// rule that confirm / edit / re-record keep working while paused.
    @Test("A paused sheet keeps Re-record and Edit usable")
    func pausedSheetKeepsReRecordAndEditUsable() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Paris"),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {},
            isPaused: true
        )
        let tree = try view.inspect()
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.reRecord").isDisabled() == false)
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.edit").isDisabled() == false)
    }

    /// WHY: the lock itself must survive — a countdown that reached 0 while
    /// RUNNING means the answer is being submitted, and a second recording
    /// would race it (#108B).
    @Test("An expired countdown still locks Re-record when not paused")
    func expiredCountdownStillLocksReRecord() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Paris"),
            autoConfirmCountdown: 0,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {},
            isPaused: false
        )
        let tree = try view.inspect()
        #expect(try tree.find(viewWithAccessibilityIdentifier: "confirmation.reRecord").isDisabled() == true)
    }

    /// WHY (#173 decision 4): a running sheet shows NO paused badge. The Pause pill it used to carry is gone — pause became a
    /// toolbar control so it works from every quiz state, not just this one
    /// screen; the spoken "pauza" still routes there.
    @Test("A running sheet shows no PAUSED badge and no pause pill")
    func runningSheetHasNoPausePill() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Paris"),
            autoConfirmCountdown: Config.autoConfirmDelaySecs,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {},
            isPaused: false
        )
        let tree = try view.inspect()
        #expect(throws: (any Error).self) { try tree.find(text: "Pause") }
        #expect(throws: (any Error).self) { try tree.find(text: "PAUSED") }
    }

    /// WHY (#171 Track I): an MCQ voice match grades the option VALUE, so the
    /// sheet must show which option that is — "A · Kocka" — or the driver
    /// cannot tell a mishearing from a correct match in the short time they have.
    @Test("An MCQ voice match renders the matched option line")
    func matchedOptionLineIsShown() throws {
        let view = AnswerConfirmationView(
            isProcessing: false,
            transcribedAnswer: .constant("Kocka"),
            autoConfirmCountdown: Config.autoConfirmDelaySecs,
            autoConfirmEnabled: true,
            onConfirm: {},
            onReRecord: {},
            matchedOption: "A · Kocka"
        )
        let tree = try view.inspect()
        #expect(throws: Never.self) { try tree.find(text: "A · Kocka") }
    }
}
