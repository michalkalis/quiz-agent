//
//  QuizViewModel+ReadoutAuto.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8 (founder 2026-12-15): the
//  read-out recorder switches itself on for the third and fourth quiz of a
//  build that could really record (`ReadoutAutoSchedule`). Decided once, at
//  quiz start; a route change mid-quiz changes nothing. Such a quiz says one
//  short line before its first question and shows a sign in the quiz bar.
//

import Foundation

extension QuizViewModel {
    /// The recorder's own conditions at quiz start: a route without voice
    /// processing (the iPhone speaker arms it), sound on, the mic allowed.
    private var readoutRecordableNow: Bool {
        !isSilentMode && !isAudioMuted && isAppForeground
            && audioService.microphonePermissionStatus == .granted
            && !silenceDetectionService.voiceProcessingRouteNow
    }

    func decideReadoutAutoRecording() {
        recordsReadoutAutomatically = false
        guard readoutRecordableNow, let quiz = readoutAutoSchedule.startRecordableQuiz() else { return }
        recordsReadoutAutomatically = true
        trackAnalytics(.readoutAutoRecording(quiz: quiz))
    }

    /// No tap, no screen change: one line in the app voice, then the question.
    func announceReadoutAutoRecording() async {
        await playPhasePrompt(.readoutRecordingNotice)
    }
}
