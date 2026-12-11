//
//  QuestionVoiceControlsTests.swift
//  HangsTests
//
//  #257.2: the quiz's hint bar is gone, so two rules replace it. A button must
//  say what the phone does with ITS command and nobody else's; and no state the
//  bar explained because the player must know it (commands off, microphone
//  refused, "didn't catch that") may go silent.
//

@testable import Hangs
import Testing

@Suite("Question voice controls")
struct QuestionVoiceControlsTests {
    // MARK: - Button state

    @Test("a word still being recognised changes no button: no intermediate fill")
    func recognisingFillsNothing() {
        // Founder 2026-12-10: only the match is shown. A half-heard word on any button would be the old progress fill.
        for certainty in [0.1, 0.6, 0.99] {
            let heard = CommandHeard(command: .next, certainty: certainty)
            #expect(QuestionVoiceControls.buttonState(for: .next, heard: heard, isArmed: true) == .listening)
            #expect(QuestionVoiceControls.buttonState(for: .answer, heard: heard, isArmed: true) == .listening)
        }
    }

    @Test("only the matched command's own button confirms")
    func matchConfirmsOnlyItsButton() {
        #expect(QuestionVoiceControls.buttonState(for: .next, heard: .fired(.next), isArmed: true) == .recognized)
        // The flash on the wrong button would tell the player the wrong word was heard.
        #expect(QuestionVoiceControls.buttonState(for: .answer, heard: .fired(.next), isArmed: true) == .listening)
    }

    @Test("a fired command flashes recognised, then the button returns to listening")
    func firedFlashesThenReturns() {
        #expect(QuestionVoiceControls.buttonState(for: .next, heard: .fired(.next), isArmed: true) == .recognized)
        #expect(QuestionVoiceControls.buttonState(for: .next, heard: nil, isArmed: true) == .listening)
    }

    @Test("a lit button means the app listens for it now: unarmed buttons stay plain")
    func unarmedStaysIdle() {
        // e.g. "answer" is withheld while the question is read; lighting it would promise a word that is not heard.
        #expect(QuestionVoiceControls.buttonState(for: .answer, heard: nil, isArmed: false) == .idle)
    }

    @Test("a disabled button never lights, even while its word is recognised")
    func disabledWins() {
        #expect(QuestionVoiceControls.buttonState(for: .next, heard: .fired(.next), isArmed: true, isDisabled: true) == .disabled)
    }

    // MARK: - Notes that replace the bar's explanations

    @Test("every reason commands do not work keeps a visible note")
    func commandsStatesKeepANote() {
        let note = { (a: ListenBar.CommandsAccessory) in
            QuestionVoiceNote.current(accessory: a, feedback: .idle, answerNote: nil, isRecording: false)
        }
        // Without these the player taps nothing and hears nothing, with no word on why.
        #expect(note(.turnOn) == .commandsOff)
        #expect(note(.preparing) == .preparing)
        #expect(note(.openSettings) == .speechOff)
        #expect(note(.micOff) == .micOff)
    }

    @Test("the notes that can be fixed offer the fix")
    func fixableNotesCarryAnAction() {
        #expect(QuestionVoiceNote.commandsOff.action == .turnOn)
        #expect(QuestionVoiceNote.speechOff.action == .openSettings)
        #expect(QuestionVoiceNote.micOff.action == .openSettings)
        #expect(QuestionVoiceNote.preparing.action == .spinner)
        #expect(QuestionVoiceNote.didNotCatch.action == nil)
    }

    @Test("a spoken command that matched nothing says so")
    func unmatchedCommandSaysDidNotCatch() {
        #expect(QuestionVoiceNote.current(accessory: nil, feedback: .unmatched, answerNote: nil, isRecording: false) == .didNotCatch)
    }

    @Test("a plain listening screen says nothing: the buttons say it themselves")
    func quietWhenNothingIsWrong() {
        for feedback in [VoiceFeedbackPhase.idle, .hearing, .recognizing, .matched] {
            #expect(QuestionVoiceNote.current(accessory: nil, feedback: feedback, answerNote: nil, isRecording: false) == nil)
        }
    }

    @Test("while the answer mic is open only its own retry hints show")
    func recordingShowsOnlyAnswerHints() {
        // Commands are not heard while recording, so a commands note would be a stale promise.
        #expect(QuestionVoiceNote.current(accessory: .turnOn, feedback: .unmatched, answerNote: nil, isRecording: true) == nil)
        #expect(QuestionVoiceNote.current(accessory: nil, feedback: .idle, answerNote: .didNotCatch, isRecording: true) == .answerDidNotCatch)
        #expect(QuestionVoiceNote.current(accessory: nil, feedback: .idle, answerNote: .spelling, isRecording: true) == .spelling)
    }

    @Test("a persistent state beats a passing miss")
    func persistentNoteWinsOverUnmatched() {
        #expect(QuestionVoiceNote.current(accessory: .micOff, feedback: .unmatched, answerNote: nil, isRecording: false) == .micOff)
    }
}
