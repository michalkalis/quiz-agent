//
//  StartSetupFlow.swift
//  Hangs
//
//  #253 — the start setup before playing (founder 2026-11-29/30): three
//  questions, one per screen, nothing picked in advance, Next only after a
//  pick, no way to close or skip it. "Who's playing?" decides how many of the
//  other two are asked: together goes straight to the Together tab, kids skip
//  the pace (a family round has no quick game).
//

import Foundation

struct StartSetupFlow: Equatable {
    enum Step: Equatable {
        case who, pace, sound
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

    /// The answers of a finished setup; pace and sound are nil when the
    /// branch skipped them.
    struct Picks: Equatable {
        let who: Who
        let pace: Pace?
        let sound: Sound?
    }

    private(set) var who: Who?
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
        case .kids: return first + [.sound]
        case .thisPhone, nil: return first + [.pace, .sound]
        }
    }

    var stepIndex: Int { steps.firstIndex(of: step) ?? 0 }

    /// Next / Done is enabled once the question on screen has an answer.
    var canContinue: Bool {
        switch step {
        case .who: who.map(whoOptions.contains) ?? false
        case .pace: pace != nil
        case .sound: sound != nil
        }
    }

    /// The button reads Done on the last question of the branch.
    var isLastStep: Bool { step == steps.last }

    mutating func pick(_ who: Who) {
        self.who = who
    }

    mutating func pick(_ pace: Pace) {
        self.pace = pace
    }

    mutating func pick(_ sound: Sound) {
        self.sound = sound
    }

    /// Next or Done: moves to the branch's next question, or returns the
    /// answers when this was the last one.
    mutating func advance() -> Picks? {
        guard canContinue else { return nil }
        switch step {
        case .who:
            switch who {
            case .multiplayer: return Picks(who: .multiplayer, pace: nil, sound: nil)
            case .kids: askedStep = .sound
            case .thisPhone, nil: askedStep = .pace
            }
            return nil
        case .pace:
            if who == nil { who = .thisPhone }
            askedStep = .sound
            return nil
        case .sound:
            let resolved = who ?? .thisPhone
            return Picks(who: resolved, pace: resolved == .kids ? nil : pace, sound: sound)
        }
    }
}
