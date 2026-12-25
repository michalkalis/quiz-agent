//
//  LivingVoiceButtonModel.swift
//  Hangs
//
//  #257.1: the logic behind `LivingVoiceButton`, kept free of SwiftUI drawing
//  so it can be tested without rendering. Founder decisions 2026-12-08: the
//  button itself shows that the app listens; with Reduce Motion everything
//  stands still. Founder 2026-12-10: no fill while a word is being recognised,
//  only a short confirmation once the command matched.
//

import SwiftUI

/// What the button is doing. The owner (quiz screen, Home) sets it from the
/// command listener; the button never decides it.
enum LivingVoiceButtonState: Equatable {
    /// Plain button: the app is not listening for this command.
    case idle
    /// The app listens for this command: orb alive, light runs along the word.
    case listening
    /// The command matched: the button floods mint for `flashDuration`. The
    /// owner returns the state to `.listening` (or `.idle`) afterwards.
    case recognized
    case disabled

    /// How long the mint flood of a matched command stays (founder 2026-12-10: at most 250 ms).
    static let flashDuration: Duration = .milliseconds(250)

    /// The orb exists only while the app listens; an idle or disabled button must
    /// look like a plain button so a lit one always means "say this now".
    var showsOrb: Bool {
        switch self {
        case .listening: true
        case .idle, .recognized, .disabled: false
        }
    }

    /// The light along the word means "say me".
    var sweepsWord: Bool { self == .listening }

    var flashesRecognized: Bool { self == .recognized }

    /// #257 (founder 2026-12-10): the word can be spoken now, so the label says
    /// so: a microphone before it and the word in quotation marks. Commands off
    /// (`.idle`) or the button unusable (`.disabled`) = a plain button.
    var offersSpokenCommand: Bool { self == .listening || self == .recognized }

    /// Frames are only produced while something moves: a plain button costs nothing.
    func animates(reduceMotion: Bool) -> Bool {
        !reduceMotion && showsOrb
    }
}

enum LivingVoiceButtonRole: Equatable {
    case primary
    case secondary
}

/// Each button has its own subtle hue (answer green, next blue, repeat purple).
enum LivingVoiceButtonHue: Equatable {
    case green
    case blue
    case violet
    case pink

    var colors: [Color] {
        switch self {
        case .green: Theme.Hangs.VoiceOrb.green
        case .blue: Theme.Hangs.VoiceOrb.blue
        case .violet: Theme.Hangs.VoiceOrb.violet
        case .pink: Theme.Hangs.VoiceOrb.pink
        }
    }
}

/// Smoothed orb motion. The orb follows the voice with a short lag (so a
/// stuttering level reads as a breathing blob, not a flicker), and its phase
/// speeds up with the level so a loud voice moves it faster. Stepped by wall
/// time, so it needs no frame counter.
struct OrbDynamics: Equatable {
    private(set) var phase: Double = 0
    private(set) var energy: Double = 0
    private var lastTime: TimeInterval?

    /// Level at rest while Reduce Motion is on: a fixed, calm orb.
    static let stillEnergy = 0.25

    mutating func step(at time: TimeInterval, level: Double, listening: Bool) {
        // A long gap (button was off screen) must not fling the orb: cap at 50 ms like a 20 fps frame.
        let dt = min(0.05, max(0, time - (lastTime ?? time)))
        lastTime = time
        let target = listening ? min(1, max(0, level)) : 0
        energy += (target - energy) * min(1, dt * 14)
        phase += dt * (1 + 2.4 * energy)
    }
}

extension QuizState {
    /// #263 (founder 2026-12-14): what a button says to VoiceOver while the app
    /// works on the player's behalf, in place of its word; nil = not busy. The
    /// screen shows a spinner there, with no text.
    var busyLabel: LocalizedStringKey? {
        switch self {
        case .processing: "Processing…"
        case .skipping: "Skipping the question"
        default: nil
        }
    }
}
