//
//  QuizViewModel+SoundQuestions.swift
//  Hangs
//
//  #267 — sound questions: a question about a sound. The server joins the clip
//  to the end of the question audio, so the first read and "Repeat" need
//  nothing here. This file is the rest: when to ask for such questions, the
//  clip on its own (on the question and on the result), and leaving a question
//  whose audio never loaded.
//

import Foundation

extension QuizViewModel {
    private static let soundReplacedNoteDuration: Duration = .seconds(4)

    /// Founder 2026-12-26: sound questions only while the app reads questions
    /// aloud, so never in a silent or a muted quiz.
    var readsQuestionsAloud: Bool {
        requestsSpokenAudio && !isAudioMuted
    }

    // MARK: - On the question

    /// Any time before the answer is recorded or sent.
    var canPlayQuestionSound: Bool {
        quizState == .askingQuestion && currentQuestion?.hasSound == true
    }

    func playQuestionSound() async {
        guard canPlayQuestionSound, soundClipPhase == .idle,
              let question = currentQuestion, let url = question.mediaUrl else { return }
        attemptLedger.record(.tap, "sound")
        readAloudFailure = nil
        soundClipPhase = .loading
        await audioDeviceState.playQuestionSound(
            from: url,
            onStart: { [weak self] in
                self?.soundClipPhase = .playing
                self?.trackAnalytics(.soundClipPlayed(screen: .question))
            },
            onEnd: { [weak self] outcome in
                guard let self, currentQuestion?.id == question.id else { return }
                if outcome == .played { heardQuestionId = question.id }
                if outcome == .failed, quizState == .askingQuestion {
                    noteReadAloud(.sound, ReadAloudOutcome(failed: true))
                }
            }
        )
        if currentQuestion?.id == question.id { soundClipPhase = .idle }
    }

    func noteQuestionHeard() {
        heardQuestionId = currentQuestion?.id
    }

    // MARK: - A sound that never loaded

    /// The question audio failed for good. A sound question nobody has heard
    /// cannot be answered, so it is skipped (never counted wrong) and the next
    /// one says why. Not under a pause or while the player types: they have the
    /// "Play sound" button and Next.
    func replaceUnheardSoundQuestion() async -> Bool {
        guard let question = currentQuestion, question.hasSound, heardQuestionId != question.id,
              quizState == .askingQuestion, !isPaused, !quizTimersController.isHeldForTyping
        else { return false }
        trackAnalytics(.soundQuestionReplaced)
        await submitSkip(unplayable: true)
        return true
    }

    /// Nothing to say when the round ended with that question.
    func showSoundReplacedNote() {
        guard nextQuestion != nil else { return }
        showsSoundReplacedNote = true
        taskBag.add(Task { [weak self, clock] in
            try? await clock.sleep(for: Self.soundReplacedNoteDuration)
            guard !Task.isCancelled else { return }
            self?.showsSoundReplacedNote = false
        }, key: .soundReplacedNote)
    }

    func dismissSoundReplacedNote() {
        taskBag.cancel(.soundReplacedNote)
        showsSoundReplacedNote = false
    }

    // MARK: - On the result

    /// The clip again, on a tap only. It holds the auto-advance like "hear it",
    /// and takes over whatever the result was saying.
    func playResultSound() {
        guard !isSilentMode, soundClipPhase == .idle, quizState.isShowingResult,
              let question = resultQuestion, let url = question.mediaUrl else { return }
        // Held as by any touch on the result, whatever part of it runs now. A
        // result that waits for "next" has no countdown to hold, but may still
        // be about to read its explanation over the clip.
        if resultPaceSeconds(afterSpokenVerdict: false) != nil {
            pauseQuiz()
        } else {
            taskBag.cancel(.autoAdvance)
        }
        readAloudFailure = nil
        soundClipPhase = .loading
        taskBag.add(Task { [weak self] in
            guard let self else { return }
            var outcome = ReadAloudOutcome()
            await audioDeviceState.stopAnyPlayingAudio()
            if let audio = try? await networkService.downloadAudio(from: url) {
                guard ownsResult(of: question) else { return }
                soundClipPhase = .playing
                trackAnalytics(.soundClipPlayed(screen: .result))
                outcome.played = await audioDeviceState.playAppSpeech(audio)
                outcome.failed = !outcome.played
            } else {
                outcome.failed = true
            }
            guard ownsResult(of: question) else { return }
            soundClipPhase = .idle
            noteReadAloud(.sound, outcome)
            if resultPaceSeconds(afterSpokenVerdict: false) == nil, !resultNextCommandArmed {
                await armResultNextCommand()
            } else {
                await audioDeviceState.startSilenceDetectionListening()
            }
        }, key: .explanationReadOut)
    }

    private func ownsResult(of question: Question) -> Bool {
        !Task.isCancelled && quizState.isShowingResult && resultQuestion?.id == question.id
    }
}
