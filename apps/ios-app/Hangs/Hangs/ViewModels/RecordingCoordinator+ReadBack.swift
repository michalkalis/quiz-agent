//
//  RecordingCoordinator+ReadBack.swift
//  Hangs
//
//  #184 track D — the confirmation sheet reads the recognised VOICE answer back.
//  Founder (car test 2026-09-21): with eyes on the road the sheet's text is
//  unreadable, so a mishearing was only discovered on the result screen. Only a
//  voice answer is read back (the answer upload lands here); an MCQ tap or a typed answer never reaches this file — the
//  founder called reading a tapped option back "useless" (#178, 2026-09-13).
//
//  Order of events: sheet opens → listener torn down (the app must not
//  transcribe its own voice, #119/#149) → TTS: the audio the answer upload
//  already brought back (#208.3, `read_back`), else the generic backend
//  endpoint (`synthesizeSpeech`, cached server-side) → THEN auto-confirm and the
//  "ok"/"again" command window arm. Arming them under the read-back would
//  spend the 5 s auto-confirm on the app talking, and open the mic to it.
//  #185 5.2: and the countdown waits until the mic is actually live again
//  (`armConfirmationCountdown`, RecordingCoordinator+SpokenAnswer).
//  #251: a due confirmation tip plays after the read-back, before that tail.
//

import Foundation
import os

extension RecordingCoordinator {
    /// Open the confirmation sheet for a voice answer and read `text` back.
    /// The auto-confirm countdown and the command window arm after the
    /// read-back (immediately when muted, empty, or on any TTS failure).
    /// `owner` (#186 step 1) is the attempt that recorded the answer — the
    /// sheet belongs to it; `nil` = the current attempt.
    /// `readBack` (#208.3): the read-back the server synthesized with the
    /// upload. Played only when it speaks exactly `text`, the sheet's text;
    /// otherwise (absent, or another text) the app synthesizes it itself.
    func presentVoiceTranscript(_ text: String, owner: AttemptID? = nil, readBack: ReadBackAudio? = nil) {
        let owner = owner ?? attemptLedger.current
        cancelAnswerReadBack()
        // #185: a new answer on the sheet — the previous one's audio is done,
        // and its countdown waits for the read-back and a live mic (5.2).
        countdownHold = .awaitingListener
        transcribedAnswer = text
        noAnswerCaptured = false
        confirmationOwner = owner
        showAnswerConfirmation = true
        verifyConfirmationInvariants(after: "presentVoiceTranscript")

        let spoken = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !spoken.isEmpty, !isMuted() else {
            readBackText = nil
            armConfirmationTail()
            return
        }
        readBackText = text

        // Self-hearing guard (#119/#149): no live input tap under app TTS.
        stopSilenceDetectionListening()
        isReadingBackAnswer = true
        setPlayingAnswerReadBack(true)

        let task = Task { [weak self] in
            guard let self else { return }
            var completed = false
            // #189 L7 (telemetry only): the read-back has no timeout, and the
            // sheet's countdown and listener wait for it — how long synthesis
            // takes in the field decides whether it needs one.
            let synthesisStartedAt = ContinuousClock.now
            let prepared = Self.preparedReadBackAudio(readBack, for: text)
            do {
                let audio: Data
                if let prepared {
                    audio = prepared
                } else {
                    audio = try await networkService.synthesizeSpeech(
                        text: spoken, language: currentSession()?.language ?? settings().language
                    )
                }
                SentryLog.info("answer read-back synthesized", category: .audio, attributes: [
                    "synthMs": Int((ContinuousClock.now - synthesisStartedAt) / .milliseconds(1)),
                    "bytes": audio.count,
                    "source": prepared == nil ? "tts" : "submit",
                ])
                try Task.checkCancellation()
                _ = try await audioService.playOpusAudio(audio)
                completed = true
                // #251: a teaching quiz's first read-back says what "again"
                // does; the countdown below arms only after it.
                await playConfirmTip()
            } catch is CancellationError {
                // cancelAnswerReadBack cancels this task and restores the flags
                // itself. #186 step 2 (found by the sequence harness): a playback
                // stopped from OUTSIDE — the mute or pause button — leaves the task
                // running, and returning here left the read-back flags latched and
                // nothing armed: the sheet never auto-confirmed and voice commands
                // stayed off. That is a read-back cut short, so fall through.
                if Task.isCancelled { return }
            } catch {
                Logger.audio.warning("🔈 Answer read-back failed: \(error, privacy: .public)")
                SentryLog.warn("answer read-back failed", category: .audio, attributes: [
                    "elapsedMs": Int((ContinuousClock.now - synthesisStartedAt) / .milliseconds(1)),
                    "error_type": String(describing: type(of: error)),
                ])
            }
            guard !Task.isCancelled else { return }
            isReadingBackAnswer = false
            setPlayingAnswerReadBack(false)
            // The sheet may have moved on (confirm / re-record / edit) while the
            // audio played — only the read-back that still owns it arms the tail.
            guard showAnswerConfirmation, transcribedAnswer == text,
                  attemptLedger.owns(owner, "answerReadBack.tail") else { return }
            if completed {
                Logger.audio.debug("🔈 Answer read back — arming confirmation tail")
            }
            armConfirmationTail()
        }
        taskBag.add(task, key: .answerReadBack)
    }

    /// The server's read-back audio, if it speaks exactly what the sheet shows
    /// (#208.3). Anything else — no read-back, a different text, audio that
    /// does not decode — returns nil and the app synthesizes it as before.
    nonisolated static func preparedReadBackAudio(_ readBack: ReadBackAudio?, for sheetText: String) -> Data? {
        guard let readBack, readBack.text == sheetText else { return nil }
        return Data(base64Encoded: readBack.audioBase64)
    }

    /// Stop an in-flight read-back (confirm, re-record, edit, cancel, dismiss).
    /// No-op when none is playing.
    func cancelAnswerReadBack() {
        guard isReadingBackAnswer else { return }
        isReadingBackAnswer = false
        taskBag.cancel(.answerReadBack)
        setPlayingAnswerReadBack(false)
        Task { [audioService] in await audioService.stopPlayback() }
    }

    /// The tail every voice-sheet opening shares: the #77 "ok"/"again" command
    /// window, and the auto-confirm countdown once that window is live (#185).
    private func armConfirmationTail() {
        armConfirmationCountdown()
    }
}
