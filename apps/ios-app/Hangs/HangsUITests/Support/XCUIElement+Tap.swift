//
//  XCUIElement+Tap.swift
//  HangsUITests
//
//  #264.2: the one way a test taps. A bare `.tap()` after a short existence
//  wait races the slow CI runner (the element exists but is still sliding in
//  or covered), so a tap waits until the element exists AND is hittable.
//  An element outside the visible area (below the fold of a scroll view, or
//  under the keyboard) is never hittable until scrolled to; XCUITest's own
//  `tap()` scrolls it into view, so such an element is tapped as soon as it
//  exists instead of waiting for a hittability it cannot reach.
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

    /// Wait until the element is tappable, then tap it: hittable, or existing
    /// outside the visible area (the tap scrolls it into view). Fails with the
    /// element's identifier when it never becomes tappable.
    func waitAndTap(
        timeout: TimeInterval = 10, file: StaticString = #filePath, line: UInt = #line
    ) {
        let tappable = NSPredicate { object, _ in
            guard let element = object as? XCUIElement, element.exists, element.hasValidFrame else { return false }
            return element.isHittable || element.isOutsideVisibleArea
        }
        let expectation = XCTNSPredicateExpectation(predicate: tappable, object: self)
        guard XCTWaiter.wait(for: [expectation], timeout: timeout) == .completed else {
            XCTFail(
                "'\(identifier)' did not become hittable within \(timeout)s (exists: \(exists))",
                file: file, line: line
            )
            return
        }
        tap()
    }

    /// A frame of {inf, inf} (an element being laid out or leaving): asking
    /// `isHittable` then fails the test ("Activation point invalid") instead
    /// of returning false, so such an element is simply not tappable yet.
    private var hasValidFrame: Bool {
        let frame = frame
        return !frame.isEmpty && frame.origin.x.isFinite && frame.origin.y.isFinite
    }

    /// The element lies (partly) outside the app's window or under the
    /// keyboard: not hittable until a scroll brings it into view.
    private var isOutsideVisibleArea: Bool {
        let app = XCUIApplication()
        let frame = frame
        if !app.windows.firstMatch.frame.contains(frame) { return true }
        let keyboard = app.keyboards.firstMatch
        return keyboard.exists && keyboard.frame.intersects(frame)
    }
}
