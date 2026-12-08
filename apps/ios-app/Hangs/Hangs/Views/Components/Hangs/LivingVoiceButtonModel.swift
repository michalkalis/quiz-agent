//
//  LivingVoiceButtonModel.swift
//  Hangs
//
//  #257.1: the logic behind `LivingVoiceButton`, kept free of SwiftUI drawing
//  so it can be tested without rendering. Founder decisions 2026-12-08: the
//  button itself shows that the app listens and what the phone is recognising;
//  with Reduce Motion everything stands still.
//

import SwiftUI

/// What the button is doing. The owner (quiz screen, Home) sets it from the
/// command listener; the button never decides it.
enum LivingVoiceButtonState: Equatable {
    /// Plain button: the app is not listening for this command.
    case idle
    /// The app listens for this command: orb alive, light runs along the word.
    case listening
    /// The phone is recognising this very command; `progress` 0…1 spreads the orb over the button.
    case recognizing(progress: Double)
    /// The command was recognised: a short mint flash. The owner returns the
    /// state to `.listening` (or `.idle`) when the flash is over.
    case recognized
    case disabled

    /// Target share of the button the orb has spread over (0 = resting orb, 1 = covers it).
    /// Recognition progress arrives in jumps, so the drawn spread eases towards this.
    var spreadTarget: Double {
        switch self {
        case let .recognizing(progress): min(1, max(0, progress))
        default: 0
        }
    }

    /// The orb exists only while the app listens; an idle or disabled button must
    /// look like a plain button so a lit one always means "say this now".
    var showsOrb: Bool {
        switch self {
        case .listening, .recognizing: true
        case .idle, .recognized, .disabled: false
        }
    }

    /// The light along the word means "say me", so it stops once the phone has
    /// started to recognise the word (the spreading orb takes over).
    var sweepsWord: Bool { self == .listening }

    var flashesRecognized: Bool { self == .recognized }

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
    /// Eased recognition spread 0…1: follows the newest progress, never snaps.
    private(set) var spread: Double = 0
    private var lastTime: TimeInterval?

    /// Level at rest while Reduce Motion is on: a fixed, calm orb.
    static let stillEnergy = 0.25

    /// Spread follows progress at this rate (1/s): a jump closes ~90% in about 0.3 s.
    static let spreadRate = 8.0

    mutating func step(at time: TimeInterval, level: Double, listening: Bool, spreadTarget: Double = 0) {
        // A long gap (button was off screen) must not fling the orb: cap at 50 ms like a 20 fps frame.
        let dt = min(0.05, max(0, time - (lastTime ?? time)))
        lastTime = time
        let target = listening ? min(1, max(0, level)) : 0
        energy += (target - energy) * min(1, dt * 14)
        phase += dt * (1 + 2.4 * energy)
        spread += (min(1, max(0, spreadTarget)) - spread) * (1 - exp(-dt * Self.spreadRate))
    }
}
