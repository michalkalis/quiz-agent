//
//  VoiceTips.swift
//  Hangs
//
//  #251 (founder 2026-11-30): spoken tips teach one thing each, spread over
//  the first quizzes instead of all in the first one, and come back now and
//  then. A tip never takes the player's time: the countdown it sits in starts
//  (or keeps standing) only after it.
//
//  - Confirmation tip: after the first voice answer is read back, in the
//    teaching quizzes of `ThinkCommandHints` (1, 2, 3, 10, 20, 40…).
//  - Answer-early tip: in quiz 4, 8, 15, 25, 35, 85, then each doubling of 85
//    (founder: "4. kvíz a môže byť napríklad 8, 15, 25, 35, 85"), off the
//    rhythm of the others. It comes on question 4 when the player let the
//    whole think time run out on question 3, otherwise on question 5.
//

import Foundation

enum VoiceTips {
    static let answerEarlyQuizzes = [4, 8, 15, 25, 35, 85]

    static func isAnswerEarlyQuiz(_ ordinal: Int) -> Bool {
        if answerEarlyQuizzes.contains(ordinal) { return true }
        guard let last = answerEarlyQuizzes.last, ordinal > last else { return false }
        var spaced = last
        while spaced < ordinal {
            spaced *= 2
        }
        return spaced == ordinal
    }

    static func isConfirmTipQuiz(_ ordinal: Int) -> Bool {
        ThinkCommandHints.isTeachingQuiz(ordinal)
    }

    /// Whether the answer-early tip comes at the start of `questionNumber`'s
    /// think window; `ranOutOn` = the last question whose think time ran out
    /// by itself in this quiz.
    static func answerEarlyDue(questionNumber: Int, ranOutOn: Int?) -> Bool {
        questionNumber == 5 || (questionNumber == 4 && ranOutOn == 3)
    }
}

/// #251: which tips this quiz has given, and where its think time last ran
/// out. Fresh per quiz.
struct VoiceTipProgress: Equatable {
    var confirmTipPlayed = false
    var answerEarlyTipPlayed = false
    var thinkRanOutOn: Int?
}
