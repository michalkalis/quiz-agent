//
//  TaskBag.swift
//  Hangs
//
//  Centralised lifecycle for keyed concurrent Tasks. Replaces a swarm of
//  `var Task?` properties in `QuizViewModel` with one `add / cancel /
//  cancelAll` API. Adding a new timer becomes a one-edit change: append a
//  case to `TaskKey` and call `taskBag.add(_:key:)` at the start site.
//

import Foundation

/// Stable identifiers for every long-lived `Task` `QuizViewModel` owns.
/// Adding a new background job means adding a case here — nothing else is
/// keyed by string, so there is no chance of typos or drift.
enum TaskKey: Hashable, Sendable {
    case autoAdvance
    case voiceSubmission
    case autoStopRecording
    case recordingHardCap // #173: hidden dead-air cap under the visible window
    case answerLimit // #260: an answer ends this long after its first word
    case silenceDetection
    case autoConfirm
    case thinkingTime
    case bargeIn
    case commandListener
    case volatileSettle
    case voiceFeedbackGlow
    case commandInputLevel // #263.5: the mic level the command buttons' orbs follow
    case commandSpeechEvents // #122 follow-up: VAD speechStarted feed for the "hearing" state
    case voiceProcessingCue // #208.7: speech paused → "processing" after a short hold, and its ceiling
    case questionReplay
    case stallWatchdog // #179: bound on the .processing/.skipping pair
    case quizStart
    case deferredAdvance // #132 E: advance fired straight from handleQuizResponse
    case recapNarration // #132 E: sequential recap TTS chunks
    case awaitingQuestion // #182: long-poll for the next question of a generating pack
    case answerReadBack // #184 track D: TTS of the recognised voice answer on the confirmation sheet
    case emptyAnswerRetry // #185 track B: "didn't catch that" prompt + the automatic re-record
    case confirmationCountdown // #185 5.2: the sheet's countdown waits for a live command listener
    case confirmationSpeechHold // #185 5.1: bound on how long speech may hold the countdown
    case confirmationListenerGrace // #260: the auto-confirm never waits longer than this for a live listener
    case inputLevel // #185 track F: the mic level the listen bar breathes with
    case quizEndPrompt // #188 G1/G3: the error / set-end line, then that screen's command window
    case quickSkipNote // #224.8: the "Skipped, correct: X" note leaves by itself
    case quickDeadline // #253.1: a quick game's time ran out; the draft or the timeout goes out
    case explanationReadOut // #188 G4: "hear it" on the result reads the explanation
    case soundReplacedNote // #267: "the sound didn't load" leaves by itself
    case roundEndPaywall // #240.9: the paywall after a round the monthly limit ended
    case voiceLimitPrompt // 2026-11-21: the once-a-month "voice answers used up" line
    case commandHeardClear // 2026-11-22: the fired preview clears after a short hold
}

/// Owns a set of `Task<Void, Never>` handles keyed by `TaskKey`. Adding a
/// new task under a key already in the bag cancels the previous handle —
/// callers no longer have to write the cancel-then-replace dance.
///
/// Marked `@MainActor` to mirror `QuizViewModel`'s isolation: every
/// mutation is serialised on the main thread, so `add`/`cancel`/`cancelAll`
/// are linearisable without extra locking.
@MainActor
final class TaskBag {
    private var tasks: [TaskKey: Task<Void, Never>] = [:]

    init() {}

    /// Store `task` under `key`, cancelling any previous task at the same
    /// key. Cancellation is fire-and-forget — the previous task observes
    /// the cancellation on its next suspension point.
    func add(_ task: Task<Void, Never>, key: TaskKey) {
        tasks[key]?.cancel()
        tasks[key] = task
    }

    /// Cancel and forget the task at `key`. No-op if no task is registered.
    func cancel(_ key: TaskKey) {
        tasks[key]?.cancel()
        tasks.removeValue(forKey: key)
    }

    /// Cancel and forget every task in the bag. Used by `resetState()` and
    /// other "stop everything" paths to avoid duplicating the per-key list.
    func cancelAll() {
        for task in tasks.values {
            task.cancel()
        }
        tasks.removeAll()
    }

    /// The task registered under `key`, finished or not.
    func task(for key: TaskKey) -> Task<Void, Never>? {
        tasks[key]
    }

    /// Test/diagnostics hook: whether a task is currently registered under
    /// `key`. Does not inspect cancellation state — a task that has finished
    /// naturally may still appear here until something replaces or cancels it.
    func contains(_ key: TaskKey) -> Bool {
        tasks[key] != nil
    }

    /// Number of registered tasks. Test/diagnostics only.
    var count: Int {
        tasks.count
    }
}
