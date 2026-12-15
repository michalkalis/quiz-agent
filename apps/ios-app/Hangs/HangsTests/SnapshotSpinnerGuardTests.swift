//
//  SnapshotSpinnerGuardTests.swift
//  HangsTests
//
//  #264.3: a system spinner (`ProgressView`) is drawn by the OS, and the frame it
//  shows when the snapshot is taken differs from machine to machine (the CI
//  runner drew `voiceButton.busy` differently from the local simulator). So a
//  screen or sample that renders one leaves the PIXEL comparison; its text
//  contract (`.txt`, the screen suites) still gates every run.
//
//  The list is declared here, not discovered at run time, and these tests pin it
//  to the truth in both directions: a screen on the list that no longer shows a
//  spinner must come back to the pixels, and a new screen that shows one must be
//  added — so nothing is skipped silently and nothing flaky slips in.
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

extension AppScreen {
    /// Screens that render a system spinner: no pixel snapshot, text contract only.
    /// Raw values (the baseline names), so the list can be read from `@Test(arguments:)`.
    nonisolated static let noPixels: Set<String> = [
        "confirmTranscribing", "signInSigningIn",
        "orderPreparing",
        "roomQuestionGrading", "roomAwaitingQuestion",
    ]

    /// The screens that get pixel snapshots.
    nonisolated static var pixelScreens: [AppScreen] { allCases.filter { !noPixels.contains($0.rawValue) } }
}

@Suite("Snapshot spinner guard (#264.3)")
@MainActor
struct SnapshotSpinnerGuardTests {
    private func rendersSpinner(_ view: AnyView, id: String) async throws -> Bool {
        var found = false
        try await ViewHosting.host(view, function: id) {
            found = try !view.inspect().findAll(ViewType.ProgressView.self).isEmpty
        }
        return found
    }

    @Test("the screens without pixels are exactly the screens that show a spinner")
    func appScreens() async throws {
        var withSpinner: Set<String> = []
        for screen in AppScreen.allCases where try await rendersSpinner(await screen.make(), id: screen.rawValue) {
            withSpinner.insert(screen.rawValue)
        }
        #expect(withSpinner.sorted() == AppScreen.noPixels.sorted())
    }

    @Test("no hero screen shows a spinner")
    func heroScreens() async throws {
        for screen in HeroScreen.allCases {
            #expect(try await !rendersSpinner(await screen.make(), id: screen.rawValue), "\(screen.rawValue) shows a spinner")
        }
    }

    @Test("no component sample shows a spinner")
    func componentSamples() async throws {
        // A sample with a spinner has no baseline (see `voiceButton.busy` in
        // ComponentSamples+Voice.swift). Removed for it: primaryButton.loading,
        // skipButton.skipping, answerOption.loading, mcqPicker.submitting,
        // listenBar.commandRecognizing / commandProcessing, and questionListenBar
        // .evaluating / .skipping / .thinkingProcessing / .readingRecognizing / .readingPreparing.
        for sample in ComponentSample.all {
            #expect(try await !rendersSpinner(sample.make(), id: sample.id), "\(sample.id) shows a spinner")
        }
    }
}
