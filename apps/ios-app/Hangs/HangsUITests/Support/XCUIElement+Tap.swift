//
//  XCUIElement+Tap.swift
//  HangsUITests
//
//  #264.2: the one way a test taps. A bare `.tap()` after a short existence
//  wait races the slow CI runner (the element exists but is still sliding in
//  or covered), so a tap waits until the element exists AND is hittable.
//

import XCTest

extension XCUIElement {
    /// Wait until the element exists and is hittable. Returns false on timeout.
    @discardableResult
    func waitUntilHittable(timeout: TimeInterval = 10) -> Bool {
        let predicate = NSPredicate(format: "exists == true AND hittable == true")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: self)
        return XCTWaiter.wait(for: [expectation], timeout: timeout) == .completed
    }

    /// Wait until the element is hittable, then tap it. Fails with the
    /// element's identifier when it never becomes tappable.
    func waitAndTap(
        timeout: TimeInterval = 10, file: StaticString = #filePath, line: UInt = #line
    ) {
        guard waitUntilHittable(timeout: timeout) else {
            XCTFail(
                "'\(identifier)' did not become hittable within \(timeout)s (exists: \(exists))",
                file: file, line: line
            )
            return
        }
        tap()
    }
}
