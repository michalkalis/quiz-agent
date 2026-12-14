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
        // Spelled out one by one: the design catalog reads the ids from the source text.
        [
            ComponentSample("voiceButton.idle") { voiceRows(.idle) }, // renders LivingVoiceButton
            ComponentSample("voiceButton.listening") { voiceRows(.listening) }, // renders LivingVoiceButton
            ComponentSample("voiceButton.recognized") { voiceRows(.recognized) }, // renders LivingVoiceButton
            ComponentSample("voiceButton.disabled") { voiceRows(.disabled) }, // renders LivingVoiceButton
            ComponentSample("voiceButton.busy") { busyRow }, // renders LivingVoiceButton
        ]
    }

    /// #263: Answer while the app grades the answer (spinner, no word) beside a normal Next.
    private static var busyRow: some View {
        HStack(spacing: 8) {
            LivingVoiceButton(title: "Answer", role: .primary, hue: .green, state: .disabled, forceStill: true, busyLabel: "Processing…") {}
            LivingVoiceButton(title: "Next (skip question)", role: .secondary, hue: .blue, state: .disabled, forceStill: true) {}
                .fixedSize(horizontal: true, vertical: false)
        }
        .padding(16)
    }

    private static func voiceRows(_ state: LivingVoiceButtonState) -> some View {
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

    /// Every tint while listening, one still frame each: green, blue, violet, and the pink of the open mic.
    static var voiceTints: [ComponentSample] {
        [
            ComponentSample("voiceButton.tints") {
                VStack(spacing: 10) {
                    LivingVoiceButton(title: "Answer", role: .primary, hue: .green, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Next", role: .primary, hue: .blue, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Repeat", role: .primary, hue: .violet, state: .listening, level: 0.6, forceStill: true) {}
                    LivingVoiceButton(title: "Listening…", role: .primary, hue: .pink, state: .listening, level: 0.6, forceStill: true, showsSpeakingCue: false) {}
                }
            },
            // #257 (2026-12-10): the answer recording that takes the whole button row; bars at rest (Reduce Motion look).
            ComponentSample("listeningAnswerButton.recording") {
                ListeningAnswerButton(level: RecordingInputLevel(), forceStill: true) {}
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
            },
            // 2026-12-11: a recording-time hint sits in the bar in place of "Listening…".
            ComponentSample("listeningAnswerButton.recordingHint") {
                ListeningAnswerButton(level: RecordingInputLevel(), forceStill: true, hint: .spelling) {}
                    .padding(.horizontal, Theme.Hangs.Spacing.md)
            },
        ]
    }

    /// The quiet lines of the solo question screen (#257.2). The busy Answer button's spinner is an
    /// indeterminate ProgressView and its sibling `ListeningAnswerButton` is snapshotted only
    /// still (`forceStill`); moving, no frame of either is the same twice.
    static var voiceLines: [ComponentSample] {
        [
            ComponentSample("voiceNoteLine.commandsOff") { QuestionVoiceNoteLine(note: .commandsOff, onTurnOn: {}, onOpenSettings: {}) },
            ComponentSample("voiceNoteLine.speechOff") { QuestionVoiceNoteLine(note: .speechOff, onTurnOn: {}, onOpenSettings: {}) },
            ComponentSample("voiceNoteLine.micOff") { QuestionVoiceNoteLine(note: .micOff, onTurnOn: {}, onOpenSettings: {}) },
            ComponentSample("voiceNoteLine.didNotCatch") { QuestionVoiceNoteLine(note: .didNotCatch, onTurnOn: {}, onOpenSettings: {}) },
            ComponentSample("voiceNoteLine.spelling") { QuestionVoiceNoteLine(note: .spelling, onTurnOn: {}, onOpenSettings: {}) },
            ComponentSample("countdownLine.full") { countdownCard(QuestionCountdownLine(seconds: 10, total: 10, isFrozen: true)) },
            ComponentSample("countdownLine.mid") { countdownCard(QuestionCountdownLine(seconds: 5, total: 10, isFrozen: true)) },
            ComponentSample("countdownLine.lastSeconds") { countdownCard(QuestionCountdownLine(seconds: 1, total: 10, isFrozen: true)) },
        ]
    }

    /// The answer time as the line on the bottom edge of the question card (founder
    /// 2026-12-10), frozen as if paused so the pixels do not depend on the second.
    @MainActor private static func countdownCard(_ line: QuestionCountdownLine) -> some View {
        HangsDeckCard(style: Theme.Hangs.Category.style(for: "geography-world"), categoryName: "Zemepis") {
            VStack(spacing: 0) {
                Text(verbatim: "Ktoré mesto leží naraz v Európe aj v Ázii?").font(.hangsTitle)
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
                line
                    .padding(.top, Theme.Hangs.Spacing.xs)
            }
        }
        .frame(height: 200)
    }
}
