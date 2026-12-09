//
//  QuestionVoiceControls.swift
//  Hangs
//
//  #257.2 (founder 2026-12-08): the quiz's voice buttons live. The hint bar
//  above the buttons is gone, so the two questions it answered are answered
//  here, as pure mappings that can be tested without drawing anything:
//
//   - what each command button shows (`buttonState`): lit while the app
//     listens for that command, filling while the phone recognises it, mint
//     once it fired;
//   - what the player must still be told when commands do not work
//     (`QuestionVoiceNote`): the states the bar spoke that no button can say.
//

import Foundation

enum QuestionVoiceControls {
    /// The command listener reports no audio level (the level meter is fed by
    /// the answer recording only), so a listening button breathes at this
    /// gentle, constant level: alive, never claiming a voice it did not hear.
    static let commandListeningLevel = 0.2

    /// The state of the button for `command`.
    /// - Parameters:
    ///   - heard: the command the phone is recognising right now (`CommandHeard`);
    ///     its certainty is the share of the word matched so far.
    ///   - isArmed: the app listens for this command in this phase.
    static func buttonState(
        for command: VoiceCommand,
        heard: CommandHeard?,
        isArmed: Bool,
        isDisabled: Bool = false
    ) -> LivingVoiceButtonState {
        if isDisabled { return .disabled }
        if let heard, heard.command == command {
            return heard.hasFired ? .recognized : .recognizing(progress: heard.certainty)
        }
        return isArmed ? .listening : .idle
    }
}

/// The one calm line the quiz screen keeps near its buttons. Every state the
/// removed hint bar named because the player must know it, none that a button
/// already says ("say repeat", "listening for commands", the command words).
enum QuestionVoiceNote: Equatable {
    /// Commands are switched off; "Turn on" fixes it.
    case commandsOff
    /// The on-device speech model is still coming.
    case preparing
    /// Speech recognition is refused; Settings fixes it.
    case speechOff
    /// The microphone is refused; no answer can be heard. Settings fixes it.
    case micOff
    /// A command was spoken but matched nothing.
    case didNotCatch
    /// The mic opened again after an empty answer.
    case answerDidNotCatch
    /// A transcript was thrown away: the answer can be spelled.
    case spelling

    /// The note for the current moment, or nil when there is nothing to tell.
    /// - Parameters:
    ///   - accessory: why commands wait (`QuizViewModel.commandsAccessory(for:)`).
    ///   - feedback: the command listener's phase (`.unmatched` = "didn't catch that").
    ///   - answerNote: the open mic's retry or spelling hint.
    ///   - isRecording: the answer mic is open.
    static func current(
        accessory: ListenBar.CommandsAccessory?,
        feedback: VoiceFeedbackPhase,
        answerNote: ListenBar.AnswerNote?,
        isRecording: Bool
    ) -> QuestionVoiceNote? {
        // While the answer mic is open no command is heard: only its own hint counts.
        if isRecording {
            switch answerNote {
            case .didNotCatch: return .answerDidNotCatch
            case .spelling: return .spelling
            case nil: return nil
            }
        }
        switch accessory {
        case .turnOn: return .commandsOff
        case .preparing: return .preparing
        case .openSettings: return .speechOff
        case .micOff: return .micOff
        case nil: break
        }
        return feedback == .unmatched ? .didNotCatch : nil
    }

    /// The control that fixes the state, if there is one.
    enum Action: Equatable {
        case turnOn
        case openSettings
        case spinner
    }

    var action: Action? {
        switch self {
        case .commandsOff: .turnOn
        case .speechOff, .micOff: .openSettings
        case .preparing: .spinner
        case .didNotCatch, .answerDidNotCatch, .spelling: nil
        }
    }
}
