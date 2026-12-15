//
//  ReadoutAutoSchedule.swift
//  Hangs
//
//  #263 — beta feedback 2026-12-14, step 263.8 (founder 2026-12-15): "Record
//  during read-out" switches itself on for the third and fourth solo quiz of
//  a build that could really record (a route without voice processing, sound
//  on, mic allowed), so the founder gets car clips without remembering the
//  switch. Only where the switch exists (TestFlight/Debug) and only on a
//  phone that already sends its answer recordings. The stored manual switch
//  is never written; the quiz keeps its own per-quiz flag
//  (`QuizViewModel.recordsReadoutAutomatically`). A new build starts the
//  count again.
//

import Foundation

nonisolated struct ReadoutAutoSchedule {
    enum Key {
        static let build = "voicePipeline.readoutAuto.build"
        static let recordableQuizzes = "voicePipeline.readoutAuto.recordableQuizzes"
    }

    /// The recordable quizzes of a build that record on their own.
    static let recordingQuizzes: ClosedRange<Int> = 3 ... 4

    var defaults: UserDefaults = .standard
    var build: String = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? ""
    /// The channel gate and "Save answer recordings" in one.
    var isEligible: () -> Bool = { VoicePipelineFlags.saveAnswerRecordings }
    var isManualSwitchOn: () -> Bool = { VoicePipelineFlags.recordDuringReadout }

    /// Count a solo quiz that starts where the read-out could be recorded.
    /// Returns its number on this build when it records on its own; nil when
    /// it does not (not eligible, the manual switch already records, or
    /// outside `recordingQuizzes`).
    func startRecordableQuiz() -> Int? {
        guard isEligible() else { return nil }
        let quiz = quizzesOnThisBuild + 1
        defaults.set(build, forKey: Key.build)
        defaults.set(quiz, forKey: Key.recordableQuizzes)
        guard !isManualSwitchOn(), Self.recordingQuizzes.contains(quiz) else { return nil }
        return quiz
    }

    /// The read-out uploader keeps sending what an automatic quiz kept, also
    /// after a restart: an upload from the car often fails on the road.
    func hasRecordedOnThisBuild() -> Bool {
        isEligible() && quizzesOnThisBuild >= Self.recordingQuizzes.lowerBound
    }

    private var quizzesOnThisBuild: Int {
        defaults.string(forKey: Key.build) == build ? defaults.integer(forKey: Key.recordableQuizzes) : 0
    }
}
