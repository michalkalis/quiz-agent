//
//  AccessibilityAuditTests.swift
//  HangsUITests
//
//  #240 — quality program from the subscription, part 240.3 (accessibility
//  guards): Xcode's built-in accessibility audit on the main screens. Issues
//  that exist today are listed in `knownIssues` (fixing them changes what the
//  player sees, so that is a founder decision); any NEW issue fails the test,
//  so a regression is caught on the PR that introduces it.
//

import XCTest

final nonisolated class AccessibilityAuditTests: XCTestCase {
    override func setUp() {
        super.setUp()
        continueAfterFailure = true
    }

    @MainActor
    func testHomeHasNoNewAccessibilityIssues() throws {
        let app = RSFlow.launch()
        HomePage(app: app).assertVisible()
        try audit(app, screen: "home")
    }

    @MainActor
    func testQuestionHasNoNewAccessibilityIssues() throws {
        let app = RSFlow.launch()
        _ = RSFlow.startQuiz(app)
        try audit(app, screen: "question")
    }

    @MainActor
    func testProfileHasNoNewAccessibilityIssues() throws {
        let app = RSFlow.launch()
        HomePage(app: app).assertVisible()
        ProfilePage(app: app).open()
        try audit(app, screen: "profile")
    }

    @MainActor
    func testSettingsHasNoNewAccessibilityIssues() throws {
        let app = RSFlow.launch()
        HomePage(app: app).assertVisible()
        SettingsPage(app: app).openSettings()
        try audit(app, screen: "settings")
    }

    // MARK: - Audit

    /// Issues are counted per audit type. Element labels come from mock data
    /// and change with fixtures, so the count per type is the stable measure:
    /// it may only go down. A higher count fails and lists that type's issues.
    @MainActor
    private func audit(_ app: XCUIApplication, screen: String) throws {
        var found: [String: [String]] = [:]
        try app.performAccessibilityAudit { issue in
            let element = issue.element
            let id = element?.identifier ?? ""
            let name = id.isEmpty ? "label:\(element?.label ?? "?")" : id
            found[Self.typeName(issue.auditType), default: []].append(name)
            return true // collected here, judged below
        }
        print("A11Y-AUDIT \(screen): \(found.mapValues(\.count).sorted { $0.key < $1.key })")
        let allowed = Self.baseline[screen] ?? [:]
        for (type, names) in found.sorted(by: { $0.key < $1.key }) {
            let limit = allowed[type] ?? 0
            XCTAssertLessThanOrEqual(
                names.count, limit,
                "\(screen): \(names.count) \(type) issues, baseline \(limit). Fix the new one: "
                    + names.sorted().joined(separator: ", ")
            )
        }
    }

    private static func typeName(_ type: XCUIAccessibilityAuditType) -> String {
        switch type {
        case .contrast: "contrast"
        case .elementDetection: "elementDetection"
        case .hitRegion: "hitRegion"
        case .sufficientElementDescription: "description"
        case .dynamicType: "dynamicType"
        case .textClipped: "textClipped"
        case .trait: "trait"
        default: "other(\(type.rawValue))"
        }
    }

    /// Issue counts when the guard was introduced (2026-12-02, iPhone 18 Pro,
    /// iOS 27.0, mock services). Fixing them changes what the player sees, so
    /// that is a founder decision; when one is fixed, lower its number.
    /// 2026-12-04 (#240.3): Settings menus named, the pack language no longer
    /// cut off, pause and progress at the 44 pt minimum. Left: the pack
    /// title's one line with "…" (wrapping changes the look) and one clipped
    /// text each on Home and Settings the audit names no element for.
    static let baseline: [String: [String: Int]] = [
        "home": ["contrast": 6, "dynamicType": 14, "hitRegion": 1, "textClipped": 2],
        // textClipped 1: iPhone 17e, the device the UI tests use on our own Mac
        // (the plan card behind Profile; none on iPhone 18 Pro).
        "profile": ["dynamicType": 22, "textClipped": 1],
        "question": ["contrast": 3, "dynamicType": 9],
        "settings": ["contrast": 3, "dynamicType": 26, "textClipped": 1],
    ]
}
