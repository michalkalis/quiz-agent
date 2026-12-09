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

    /// Every tint while listening, one still frame each: green, blue, violet, and the pink of the open mic.
    static var voiceTints: [ComponentSample] {
        [
            ComponentSample("voiceButton.tints") {
                VStack(spacing: 10) {
                    LivingVoiceButton(title: "Answer", role: .primary, hue: .green, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Next", role: .primary, hue: .blue, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Repeat", role: .primary, hue: .violet, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Listening…", role: .primary, hue: .pink, state: .listening, level: 0.6, forceStill: true) {}
                }
            },
        ]
    }

    /// The quiet lines of the solo question screen (#257.2). `QuestionProgressLine` is an
    /// indeterminate ProgressView and `ListeningAnswerButton` follows the live mic: no frame
    /// of them is the same twice, so they have a guide row and no snapshot.
    static var voiceLines: [ComponentSample] {
        let notes: [(String, QuestionVoiceNote)] = [
            ("commandsOff", .commandsOff), ("speechOff", .speechOff), ("micOff", .micOff),
            ("didNotCatch", .didNotCatch), ("spelling", .spelling),
        ]
        return notes.map { name, note in
            ComponentSample("voiceNoteLine.\(name)") { QuestionVoiceNoteLine(note: note, onTurnOn: {}, onOpenSettings: {}) }
        } + [
            ComponentSample("countdownLine.default") { QuestionCountdownLine(seconds: 27) },
            ComponentSample("countdownLine.lastSeconds") { QuestionCountdownLine(seconds: 3) },
        ]
    }
}
