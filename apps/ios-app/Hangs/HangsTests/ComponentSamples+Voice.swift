//
//  ComponentSamples+Voice.swift
//  HangsTests
//
//  #257.1: the living voice buttons, frozen per state. `forceStill` is set:
//  it is the one mode where the orb stands still, so the pixels are the same
//  on every run (the moving orb has no snapshot, like the other voice glows).
//

@testable import Hangs
import SwiftUI

nonisolated extension ComponentSample {
    static var voiceButtons: [ComponentSample] {
        let states: [(String, LivingVoiceButtonState)] = [
            ("idle", .idle), ("listening", .listening), ("recognizing", .recognizing(progress: 0.5)),
            ("recognized", .recognized), ("disabled", .disabled),
        ]
        return states.map { name, state in
            ComponentSample("voiceButton.\(name)") {
                VStack(spacing: 10) {
                    HStack(spacing: 10) {
                        LivingVoiceButton(title: "Answer", role: .primary, hue: .green, state: state, level: 0.6, forceStill: true) {}
                        LivingVoiceButton(title: "Next", role: .secondary, hue: .blue, state: state, level: 0.6, forceStill: true) {}
                        LivingVoiceButton(title: "Repeat", role: .secondary, hue: .violet, state: state, level: 0.6, forceStill: true) {}
                    }
                    HangsCard {
                        LivingVoiceButton(title: "Next", role: .secondary, hue: .blue, state: state, level: 0.6, onCard: true, forceStill: true) {}
                    }
                }
            }
        }
    }
}
