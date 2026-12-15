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
}
