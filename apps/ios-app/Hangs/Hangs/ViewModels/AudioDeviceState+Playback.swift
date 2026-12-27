//
//  AudioDeviceState+Playback.swift
//  Hangs
//
//  TTS/feedback playback + mute — the isPlayingQuestionTTS writers (#113 T2).
//  The flag itself stays façade-resident (decision 4); this file writes it
//  only through the injected get/set closures.
//

import Foundation
import os

// MARK: - Audio Playback

extension AudioDeviceState {
    /// Play question TTS audio, then resume silence-detection listening and start recording/timer.
    func playQuestionAudio(from urlString: String) async {
        // Store URL for re-playing on demand
        setCurrentQuestionAudioUrl(urlString)
        // #186 step 1: the tail below arms the countdown that auto-starts the
        // mic — only for the question this read belongs to. (The audio URL is
        // no owner: it is session-scoped and identical across questions.)
        let owner = attemptLedger.current

        // Mute guard: skip TTS but still start silence detection + timer/recording.
        // #208: nobody read the question out, so the think window waits a
        // silent reading pause first (voice commands are live through it).
        guard !isMuted() else {
            await startSilenceDetectionListening()
            guard isAskingQuestion(), attemptLedger.ownsQuestion(owner, "questionReadOut.mutedTail") else { return }

            if !isRerecording() {
                startThinkingTimeCountdown(true)
            }
            return
        }

        // Stop silence detection before TTS to avoid AVAudioEngine + AVPlayer conflict
        // (SpeechAnalyzer's RealtimeMessenger crashes when both run simultaneously).
        // isPlayingQuestionTTS closes the command window for the duration (77.5).
        // #208.7: unless an echo-cancelling listener is already live — then it
        // stays up and the question's commands work during the read.
        questionReadOutGeneration += 1
        let generation = questionReadOutGeneration
        let keptListener = beginQuestionRead()
        setPlayingQuestionTTS(true)
        if !keptListener {
            takeListenerDownForSpeech(recording: ReadoutClip(role: .question, url: urlString, text: nil))
        }

        let outcome = await playQuestionTTSWithRetry(from: urlString, generation: generation)
        endReadout()
        if outcome == .played { questionHeard() }
        // #186 step 2: when the read-out ended — the one timing a field dump
        // needs to replay what the driver heard (and what cut it short).
        attemptLedger.record(.prompt, "questionReadOut.end", outcome == .played ? "completed" : "cut")

        // Restart silence detection (+ command listener) after TTS finishes —
        // unless a replay took the read-out over (#186 step 2, found by the
        // sequence harness): clearing the flag under it let the hands-free
        // start open the mic over the replay. The replay's own tail does both.
        if generation == questionReadOutGeneration {
            // The think line comes next and arms the listener after itself:
            // arming it here only to tear it down for the line was the pause
            // the founder heard between the question and "Think." (TF b92).
            await endQuestionReadOut(rearm: isRerecording() || !thinkLineFollowsRead())
        }

        // After TTS finishes (or was interrupted by barge-in): the think
        // window, then auto-record (#200: always on). A re-record opens the mic
        // on its own.
        guard isAskingQuestion(), attemptLedger.ownsQuestion(owner, "questionReadOut.tail") else { return }

        // #267: a sound question nobody heard cannot be answered; another one
        // takes its place instead of a think window.
        if outcome == .failed, await replaceUnheardQuestion() { return }

        if !isRerecording() {
            startThinkingTimeCountdown(false)
        }
    }

    /// A question read (or replay) this call still owns has ended: clear the
    /// flag and bring the listener back — unless it stayed up through the read
    /// (#208.7), where re-arming would only re-mint its streams and drop a
    /// command said as the read ended.
    private func endQuestionReadOut(rearm: Bool = true) async {
        let stillLive = isListenerKeptThroughRead() && silenceDetectionService.isListening
        endQuestionRead()
        setPlayingQuestionTTS(false)
        if rearm, !stillLive { await startSilenceDetectionListening() }
    }

    /// What became of the question read a pause held (#200).
    enum HeldReadOut {
        /// Nothing was being read when the quiz was paused.
        case notHeld
        /// The read goes on: the held clip plays on, or it was still
        /// downloading and starts by itself now.
        case continuing
        /// The clip is gone (stopped, interrupted, muted meanwhile).
        case lost
    }

    /// #200 (founder, TF 2026-10-12): a pause during the question read HOLDS
    /// it instead of ending it, so play continues the sentence the driver was
    /// hearing. `false` when no read is in flight — the caller silences
    /// whatever else is playing.
    func holdQuestionReadOut() -> Bool {
        // An answer or a skip ends a pause without play: never inherit the
        // hold such a pause left behind.
        heldQuestionReadOut = nil
        guard isAskingQuestion(), isPlayingQuestionTTS() else { return false }
        heldQuestionReadOut = questionReadOutGeneration
        // Nothing to hold yet while the clip downloads: `playQuestionClip`
        // then never starts it.
        _ = audioService.pausePlayback()
        return true
    }

    /// #200: let go of the read `holdQuestionReadOut()` held and say what
    /// became of it, so the caller never lets the think window run over a
    /// question the driver only half heard.
    func releaseQuestionReadOut() -> HeldReadOut {
        guard let held = heldQuestionReadOut else { return .notHeld }
        heldQuestionReadOut = nil
        if audioService.resumePlayback() { return .continuing }
        return isPlayingQuestionTTS() && held == questionReadOutGeneration ? .continuing : .lost
    }

    /// Read the question aloud, retrying ONCE after a short settle (#171).
    ///
    /// A failed read is the worst possible failure of this app: the countdown
    /// runs, the screen looks normal and the user hears nothing (founder, TF
    /// 2026-09-05 — the FIRST question of a quiz). The stall the retry rescues
    /// is a hardware-settle race (AVPlayer never leaves
    /// `.waitingToPlayAtSpecifiedRate`, the 5 s stall timer throws
    /// `playbackFailed`), so a second attempt after a settle actually speaks.
    /// Both attempts still report to Sentry — the retry hides no failure, it
    /// only stops the silence.
    ///
    /// A supersede (barge-in, mute mid-read, a newer read) surfaces as
    /// `CancellationError` and must NOT be retried: the app would talk over
    /// whatever took over.
    private func playQuestionTTSWithRetry(from urlString: String, generation: Int) async -> ReadOutcome {
        do {
            try await playQuestionClip(from: urlString, generation: generation)
            return .played
        } catch is CancellationError {
            return .cut
        } catch {
            Logger.audio.warning("⚠️ Failed to play question audio: \(error, privacy: .public)")
            // Don't fail the quiz if audio doesn't play — but fail loud to Sentry.
            Self.reportAudioFailure(error, kind: "question")
        }

        // Nothing to rescue if the question is gone, the user muted meanwhile,
        // or a newer read took over.
        guard isAskingQuestion(), !isMuted(), generation == questionReadOutGeneration else { return .cut }

        try? await Task.sleep(for: .milliseconds(300))

        do {
            try await playQuestionClip(from: urlString, generation: generation)
            return .played
        } catch is CancellationError {
            return .cut // superseded — the newer owner speaks
        } catch {
            Logger.audio.warning("⚠️ Question audio retry failed: \(error, privacy: .public)")
            Self.reportAudioFailure(error, kind: "question-retry")
            questionReadFailed()
            return .failed
        }
    }

    /// How a question read ended: to its end, stopped by something newer, or
    /// never played although it was retried.
    private enum ReadOutcome {
        case played, cut, failed
    }

    /// One question clip: download, then play — unless a pause took hold of
    /// this read while it downloaded (#200). Then it never starts
    /// (`CancellationError`), and play reads the question again.
    /// #235.2: the same when the player moved on while it downloaded (a tap to
    /// answer, an option, mute): a late clip would read the question into the
    /// open mic or over the result.
    /// #267: and when a newer read (a replay, the sound on its own) took over
    /// meanwhile: the late clip would cut it off.
    private func playQuestionClip(from urlString: String, generation: Int) async throws {
        let audioData = try await networkService.downloadAudio(from: urlString)
        guard heldQuestionReadOut != generation, isAskingQuestion(), !isMuted(),
              generation == questionReadOutGeneration else { throw CancellationError() }
        noteReadoutPlayback(audioData)
        _ = try await audioService.playOpusAudio(audioData)
    }

    /// Whether the on-demand "replay question" control can actually do something:
    /// audio is not muted AND a question audio URL is known. The replay button must
    /// track this capability (`.disabled(!canReplayAudio)`) rather than look interactive
    /// while silently no-opping when the backend supplied no question audio (#59.5).
    var canReplayAudio: Bool {
        !isMuted() && currentQuestionAudioUrl() != nil
    }

    /// Replay/restart the current question's TTS on demand WITHOUT re-arming the
    /// think countdown or auto-record (Decision 2 of the voice-answer
    /// screen fix). Unlike `playQuestionAudio(from:)`, this plays audio only —
    /// it never calls `startThinkingTimeCountdown()`, so
    /// a running countdown is left untouched and no new one is armed. Harmless
    /// no-op when muted (no audio to replay) or when no question URL is known.
    ///
    /// Tap-anywhere-on-question (founder, 2026-07-11): a tap DURING question TTS
    /// (the initial read or an earlier replay) restarts playback from the top.
    /// `isPlayingQuestionTTS` flags the in-flight TTS to stop; the playback run
    /// is registered in the task bag so a newer tap cancels the older run before
    /// stopping its audio — otherwise the interrupted run's tail would clear the
    /// flag and re-arm the SpeechAnalyzer engine while the new AVPlayer playback
    /// is still going (the engine + player conflict documented above).
    func replayQuestionAudio() async {
        // #185 (sequence harness seed 186209): never while an answer is being
        // recorded or sent. A mic tap landing in the same instant owns the
        // question — a replay after it would tear the recording's engine down
        // and play under it, and the next prompt would cut it short.
        guard !isMuted(), let urlString = currentQuestionAudioUrl() else { return }
        await playOverQuestion(from: urlString, kind: "question-replay", onEnd: { [weak self] outcome in
            if outcome == .played { self?.questionHeard() }
        })
    }

    /// #267: the sound of a sound question on its own, on the replay's path, so
    /// it obeys the same rules against the microphone, the command listener and
    /// the countdown. A tap is explicit, so it plays in a muted quiz too.
    func playQuestionSound(
        from urlString: String,
        onStart: @escaping @MainActor () -> Void,
        onEnd: @escaping @MainActor (SoundClipOutcome) -> Void
    ) async {
        await playOverQuestion(from: urlString, kind: "question-sound", onStart: onStart, onEnd: onEnd)
    }

    /// Plays one clip while the question is open, without touching its countdown.
    /// `onEnd` is not called when a newer clip or a teardown took over.
    private func playOverQuestion(
        from urlString: String,
        kind: String,
        onStart: @escaping @MainActor () -> Void = {},
        onEnd: @escaping @MainActor (SoundClipOutcome) -> Void
    ) async {
        guard !isAnswerInProgress() else { return }
        let owner = attemptLedger.current
        let startedOnQuestion = isAskingQuestion()

        // Re-entrancy: neutralise any previous replay run FIRST so its tail
        // can't interleave with this one, then stop the in-flight TTS so this
        // tap restarts the question cleanly instead of layering playback.
        taskBag.cancel(.questionReplay)
        if isPlayingQuestionTTS() {
            await stopAnyPlayingAudio()
        }

        let run = Task { [weak self] in
            guard let self, !self.isAnswerInProgress() else { return }

            // Stop silence detection before TTS to avoid the AVAudioEngine + AVPlayer
            // conflict (SpeechAnalyzer's RealtimeMessenger crashes if both run).
            questionReadOutGeneration += 1
            let generation = questionReadOutGeneration
            let keptListener = beginQuestionRead() // #208.7, as in playQuestionAudio
            setPlayingQuestionTTS(true)
            if !keptListener { stopSilenceDetectionListening() }

            let outcome: SoundClipOutcome
            do {
                let audioData = try await networkService.downloadAudio(from: urlString)
                // #267: a clip that lands after the player moved on (the mic is
                // open, the answer is sent, the quiz is paused, the next
                // question is up) must never start.
                guard !Task.isCancelled, !isAnswerInProgress(), isAskingQuestion() == startedOnQuestion,
                      heldQuestionReadOut != generation,
                      attemptLedger.ownsQuestion(owner, "questionReplay")
                else { throw CancellationError() }
                onStart()
                _ = try await audioService.playOpusAudio(audioData)
                attemptLedger.record(.prompt, "questionReplay.end", "completed") // #186 step 2
                outcome = .played
            } catch {
                attemptLedger.record(.prompt, "questionReplay.end", "cut")
                Logger.audio.warning("⚠️ Failed to play \(kind, privacy: .public): \(error, privacy: .public)")
                Self.reportAudioFailure(error, kind: kind)
                let wasCut = error is CancellationError || (error as? URLError)?.code == .cancelled
                outcome = wasCut ? .cut : .failed
            }

            // Cancelled = a newer tap (or teardown) took over: it owns the
            // silence-detection restart, so only clear the flag — it must not
            // leak `true` past the run, but re-arming the engine here would
            // race the newer run's playback.
            guard !Task.isCancelled else {
                if generation == questionReadOutGeneration {
                    endQuestionRead()
                    setPlayingQuestionTTS(false)
                }
                return
            }

            onEnd(outcome)

            // Restart silence detection (and barge-in) after TTS finishes — but
            // deliberately NO timer re-arming, unlike playQuestionAudio's tail.
            // A newer read that took over owns the flag (#186 step 2).
            guard generation == questionReadOutGeneration else { return }
            await endQuestionReadOut()
        }
        taskBag.add(run, key: .questionReplay)
        await run.value
    }

    /// Play feedback audio from URL, returning the playback duration.
    /// `rearmListener: false` leaves the command window closed after it: the
    /// caller plays more app speech straight after and re-arms itself (#251).
    func playFeedbackAudio(from urlString: String, rearmListener: Bool = true) async -> TimeInterval {
        await withCommandWindowClosed(rearm: rearmListener, recording: ReadoutClip(role: .result, url: urlString)) {
            do {
                let audioData = try await networkService.downloadAudio(from: urlString)
                noteReadoutPlayback(audioData)
                let duration = try await audioService.playOpusAudio(audioData)
                return duration
            } catch {
                Logger.audio.warning("⚠️ Failed to play feedback audio: \(error, privacy: .public)")
                Self.reportAudioFailure(error, kind: "feedback")
                return 3.0 // Default fallback duration
            }
        }
    }

    /// Play feedback audio from base64 string, returning the playback duration
    /// (`rearmListener` as in `playFeedbackAudio(from:rearmListener:)`).
    func playFeedbackAudioBase64(_ base64: String, rearmListener: Bool = true) async -> TimeInterval {
        await withCommandWindowClosed(rearm: rearmListener, recording: ReadoutClip(role: .result)) {
            do {
                noteReadoutPlayback(Data(base64Encoded: base64))
                let duration = try await audioService.playOpusAudioFromBase64(base64)
                return duration
            } catch {
                Logger.audio.warning("⚠️ Failed to play base64 feedback audio: \(error, privacy: .public)")
                return 3.0 // Default fallback duration
            }
        }
    }

    /// #188 G1–G4: play an app-composed line (error, score, quota, explanation)
    /// with the command window CLOSED, like the result feedback. Never re-arms:
    /// what listens next depends on the screen, so the caller decides.
    /// `keepsEngine` (#263.9): the line right before the answer mic — the
    /// caller already closed the command window and held the engine for it
    /// (`RecordingCoordinator.holdMicForPrompt`), so the engine stays up.
    /// `readout` (#263.8): the clip the read-out diagnostic may record (the
    /// explanation); `nil` for every other line.
    /// `false` when the clip could not be played (being cut short is no failure).
    @discardableResult
    func playAppSpeech(_ audio: Data, keepsEngine: Bool = false, readout: ReadoutClip? = nil) async -> Bool {
        setPlayingFeedbackTTS(true)
        if !keepsEngine { takeListenerDownForSpeech(recording: readout) }
        defer { setPlayingFeedbackTTS(false) }
        noteReadoutPlayback(audio)
        do {
            _ = try await audioService.playOpusAudio(audio)
        } catch is CancellationError {
            // Cut short by whatever speaks or happens next.
        } catch {
            Logger.audio.warning("⚠️ Failed to play app speech: \(error, privacy: .public)")
            endReadout()
            return false
        }
        endReadout()
        return true
    }

    /// Run feedback playback with the command window CLOSED (#119 root cause
    /// #3): `handleAnswerResponse` transitions to `.showingResult`, arms the
    /// command listener and only then plays the feedback, so the recognizer sat
    /// on a live input tap while the app talked — the build-33 field transcripts
    /// "you said proud answer proud" and "he is proud of you" are the app
    /// hearing itself. Mirrors what `playQuestionAudio` already does for the
    /// question read: flag + tear the listener down, play, then re-arm.
    ///
    /// #251 (founder TF 2026-11-27, "pauza medzi odpoveďou a vysvetlením je
    /// zbytočne dlhá"): `rearm: false` when the explanation follows the
    /// verdict. Starting the recognizer only to tear it down for the next clip
    /// put its whole start-up between the two lines.
    private func withCommandWindowClosed(
        rearm: Bool,
        recording clip: ReadoutClip,
        _ play: () async -> TimeInterval
    ) async -> TimeInterval {
        setPlayingFeedbackTTS(true)
        takeListenerDownForSpeech(recording: clip) // #263.8: the result's read-out diagnostic

        let duration = await play()
        endReadout()

        setPlayingFeedbackTTS(false)
        guard rearm else { return duration }
        // Auto-advance can start the NEXT question's read while long feedback is
        // still playing; that read owns the engine (and stopped it on the way
        // in), so re-arming here would put the mic live under question TTS.
        // #149: that condition is no longer restated here — the choke point's
        // capture predicate already covers ANY in-flight TTS, and every tail
        // asking the same question in its own words is what this issue fixed.
        await startSilenceDetectionListening()
        return duration
    }

    /// Toggle mute and make it take effect immediately: the `isMuted` guards in
    /// the play paths only gate *starting* playback, so muting mid-read must also
    /// stop the in-flight TTS (founder bug 2026-07-11). The interrupted play run's
    /// tail (silence-detection restart + timer arming) proceeds as after barge-in.
    ///
    /// #208 (founder 2026-10-16): `setMuted` writes the persisted preference,
    /// so the mute holds for the next quiz until the player changes it.
    func toggleMute() async {
        setMuted(!isMuted())
        guard isMuted() else { return }

        // #179 (founder TF 2026-09-14, finding 7): mute means silence NOW, whatever
        // is talking. The old `isPlayingQuestionTTS()` condition only covered the
        // question read, so muting during the options/replay/feedback playback left
        // the app speaking with the button already showing "muted". Cancel the
        // replay run too: one still between its download and its playback would
        // otherwise start speaking a moment AFTER the mute.
        taskBag.cancel(.questionReplay)
        await stopAnyPlayingAudio()

        // …and then own the restart that cancellation just orphaned (PR #156
        // review). The replay run tears the command listener down on its way in,
        // and its cancelled branch deliberately re-arms nothing — it assumes a
        // NEWER playback owner took over. Mute is not one. Mute is output-only
        // here (`mayCaptureAudio` never reads it, and `playQuestionAudio`'s muted
        // branch arms listening itself), so voice commands must keep working
        // through a silent question. Clearing the flag first both removes the race
        // with the cancelled run's own tail and lets the capture gate say yes.
        setPlayingQuestionTTS(false)
        await startSilenceDetectionListening()
    }

    /// Stop any currently playing audio (cleanup during state transitions)
    func stopAnyPlayingAudio() async {
        await audioService.stopPlayback()

        Logger.audio.debug("🔇 Stopped any playing audio for state transition")
    }
}
