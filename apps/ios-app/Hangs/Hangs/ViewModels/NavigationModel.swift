//
//  NavigationModel.swift
//  Hangs
//
//  Issue #111 (navigation as owned state). Owns the pushed-stack path for
//  ContentView's single root NavigationStack, replacing the old notification
//  broadcast + view-identity-reset bridge. Teardown is reactive: it
//  clears whenever `quizState` ENTERS `.startingQuiz` (not merely "leaves
//  .idle" — see issue-111 gate note 1), which makes it structurally impossible
//  to start a quiz (voice, error-retry, or any of the 9 `startNewQuiz` sites)
//  without also tearing the pushed stack down.
//

import Combine
import SwiftUI

/// The pushed-stack routes on ContentView's root `NavigationStack`. A plain
/// value enum (no associated values) so it stays `Hashable` for
/// `NavigationStack(path:)` / `NavigationLink(value:)` — see issue-111 gate
/// note 2.
enum AppRoute: Hashable {
    case settings
    /// The Profile, pushed from the button at Home's top left.
    case profile
    case myPacks
    /// #216.3: every stat card, behind the Profile's "All stats" row.
    case allStats
    /// #267: who made the sounds, behind the Settings row.
    case soundCredits
    #if DEBUG
        case debugLog
        /// #257.1: every state of the living voice buttons, with an audio-level slider.
        case voiceButtonGallery
    #endif
}

/// Owns the navigation surface for ContentView's root stack: the pushed
/// route path and the presented-ness of the custom-pack order sheet (#138).
/// Both are cleared atomically the moment `quizState` enters `.startingQuiz`,
/// so a quiz start from anywhere — voice "start" over a pushed stack,
/// error-retry, or a button — always tears the surface down; there is no
/// per-call-site teardown to forget.
@MainActor
final class NavigationModel: ObservableObject {
    /// Typed (not `NavigationPath`) so the model can see *which* routes are
    /// mounted.
    @Published var path: [AppRoute] = []

    /// The #138 create-pack modal. It lives here rather than in SettingsView's
    /// `@State` for the same reason the old OrderProgress flag did: quiz-start
    /// teardown has to be able to collapse it in the SAME step that empties the
    /// path, otherwise "Start quiz" from a delivered pack leaves the sheet
    /// covering the fresh QuestionView.
    @Published var orderFlowPresented = false

    /// Resets the whole nav surface — the pushed path + the order sheet —
    /// in one step, so no in-between state is ever observable. A quiz started
    /// from a pushed screen (a pack in My packs, a spoken "start") plays on
    /// the root.
    func clearAll() {
        path = []
        orderFlowPresented = false
    }

    /// Home is on screen: the root with nothing pushed.
    var isHomeOnTop: Bool {
        path.isEmpty
    }

    /// Reactive teardown seam: called from ContentView's
    /// `.onReceive(viewModel.$quizState)`. Clears iff `new` is
    /// `.startingQuiz` — the sole quiz-start transition, for every
    /// predecessor (`.idle` today; `.error` too once #110's retry transition
    /// lands). QuizState's Equatable compares cases only (associated values
    /// ignored), so plain `==` already matches `.error(...)` correctly here.
    ///
    /// The start itself stays on Home, so the player can push the Profile while
    /// a slow server answers. Every state after it is a quiz screen on the
    /// root, so the quiz (or its error screen) must not arrive hidden behind the
    /// Profile the player opened meanwhile.
    func handleQuizStateChange(_ new: QuizState) {
        switch new {
        case .startingQuiz:
            clearAll()
        case .idle:
            break
        default:
            if path.contains(.profile) { path = [] }
        }
    }
}
