//
//  StartSetupFlow.swift
//  Hangs
//
//  #253 — the start setup before playing (founder 2026-11-29/30, 2026-12-01):
//  three questions, one per screen, nothing picked in advance. Since
//  2026-12-02 "Skip" in the top bar leaves it on any question. A tap on an answer moves on by itself; a swipe goes back
//  to an earlier question, and forward only as far as the questions already
//  answered allow. "Who's playing?" decides how many of the others are
//  asked: together goes straight to the Together tab (its host sets the
//  rules in the lobby), kids add the kids' age and skip the pace (a family
//  round has no quick game).
//

import Foundation

struct StartSetupFlow: Equatable {
    /// The raw value names the step in `start_setup_skipped`.
    enum Step: String {
        case who, age, pace, sound
    }

    enum Who: String, CaseIterable {
        case thisPhone = "this_phone"
        case kids
        case multiplayer
    }

    enum Pace: String, CaseIterable {
        case fast
        case explained
    }

    enum Sound: String, CaseIterable {
        case voice
        case quiet
    }

    /// The answers of a finished setup; pace, sound and the kids' age are nil
    /// when the branch skipped them.
    struct Picks: Equatable {
        let who: Who
        let pace: Pace?
        let sound: Sound?
        var band: FamilyBand?
    }

    private(set) var who: Who?
    private(set) var band: FamilyBand?
    private(set) var pace: Pace?
    private(set) var sound: Sound?
    private var askedStep: Step = .who

    /// The options of "Who's playing?", read live: the family topics and the
    /// server switches can arrive after the setup is on screen.
    var whoOptions: [Who] = [.thisPhone] {
        didSet {
            if askedStep == .who, let who, !whoOptions.contains(who) { self.who = nil }
        }
    }

    /// The question on screen. With one option left "Who's playing?" has
    /// nothing to ask: this phone, so the setup starts at the pace.
    var step: Step {
        askedStep == .who && whoOptions.count < 2 ? .pace : askedStep
    }

    /// The steps of this branch, for the page dots.
    var steps: [Step] {
        let first: [Step] = whoOptions.count < 2 ? [] : [.who]
        switch who {
        case .multiplayer: return first
        case .kids: return first + [.age, .sound]
        case .thisPhone, nil: return first + [.pace, .sound]
        }
    }

    var stepIndex: Int { steps.firstIndex(of: step) ?? 0 }

    /// A swipe back has an earlier question to show.
    var canGoBack: Bool { stepIndex > 0 }

    /// A swipe forward is only for a question the player already reached:
    /// the one on screen is answered and the branch has one after it.
    var canGoForward: Bool { stepIndex + 1 < reachableSteps.count }

    func isAnswered(_ step: Step) -> Bool {
        switch step {
        case .who: who.map(whoOptions.contains) ?? false
        case .age: band != nil
        case .pace: pace != nil
        case .sound: sound != nil
        }
    }

    /// A tap on an answer: picks it and moves on, or returns the answers when
    /// it was the branch's last question.
    mutating func pick(_ who: Who) -> Picks? {
        self.who = who
        return advance()
    }

    mutating func pick(_ band: FamilyBand) -> Picks? {
        self.band = band
        return advance()
    }

    mutating func pick(_ pace: Pace) -> Picks? {
        self.pace = pace
        if who == nil { who = .thisPhone }
        return advance()
    }

    mutating func pick(_ sound: Sound) -> Picks? {
        self.sound = sound
        return advance()
    }

    /// The pages a swipe can reach: every question up to the first one
    /// without an answer, the one on screen at least.
    var reachableSteps: [Step] {
        var reachable: [Step] = []
        for step in steps {
            reachable.append(step)
            if !isAnswered(step) { break }
        }
        return reachable.count > stepIndex ? reachable : Array(steps.prefix(stepIndex + 1))
    }

    /// A swipe landed on a page; only a reachable one counts.
    mutating func show(_ step: Step) {
        guard reachableSteps.contains(step) else { return }
        askedStep = step
    }

    mutating func goBack() {
        guard canGoBack else { return }
        askedStep = steps[stepIndex - 1]
    }

    mutating func goForward() {
        guard canGoForward else { return }
        askedStep = steps[stepIndex + 1]
    }

    private mutating func advance() -> Picks? {
        guard isAnswered(step) else { return nil }
        if step == steps.last {
            let resolved = who ?? .thisPhone
            if resolved == .multiplayer { return Picks(who: .multiplayer, pace: nil, sound: nil) }
            if resolved == .kids { return Picks(who: .kids, pace: nil, sound: sound, band: band) }
            return Picks(who: resolved, pace: pace, sound: sound)
        }
        askedStep = steps[stepIndex + 1]
        return nil
    }
}
