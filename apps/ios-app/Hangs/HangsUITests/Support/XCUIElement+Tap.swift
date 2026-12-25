//
//  XCUIElement+Tap.swift
//  HangsUITests
//
//  #264.2: the one way a test taps. A bare `.tap()` after a short existence
//  wait races the slow CI runner, so a tap waits for the element to exist
//  (failing with its identifier if it never does), then uses XCUITest's own
//  `tap()`, which waits for the app to idle and scrolls the element into
//  view. No `isHittable` check: on the slow CI simulator it reported elements
//  that `tap()` reaches as not hittable, or failed outright on an element
//  whose frame was not settled ("Activation point invalid").
//

import XCTest

extension XCUIElement {
    /// Wait until the element exists, then tap it. Fails with the element's
    /// identifier when it never appears.
    func waitAndTap(
        timeout: TimeInterval = 10, file: StaticString = #filePath, line: UInt = #line
    ) {
        guard waitForExistence(timeout: timeout) else {
            XCTFail("'\(identifier)' did not appear within \(timeout)s", file: file, line: line)
            return
        }
        tap()
    }

    /// The element is laid out and has stopped moving: its frame is non-empty
    /// and the same on two reads in a row. The replacement for an `isHittable`
    /// wait on things that animate in (a popping menu, a button swapping
    /// places): on the slow CI simulator the `isHittable` query itself records
    /// a test failure while the frame is unsettled ("Failed to determine
    /// hittability … Activation point invalid", release run 49754047116), so
    /// waiting on it can never pass. Reading `frame` records nothing.
    func waitForSettledFrame(timeout: TimeInterval = 10) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        var last = CGRect.null
        while Date() < deadline {
            let now = exists ? frame : .null
            if !now.isEmpty, now == last { return true }
            last = now
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
        }
        return false
    }

    /// Tap the middle of the element's frame. Unlike `tap()` this asks for no
    /// hit point, so it cannot fail on "Activation point invalid"; use it only
    /// after `waitForSettledFrame()`, and check what the tap was meant to open.
    func tapAtCenter() {
        coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
    }
}
