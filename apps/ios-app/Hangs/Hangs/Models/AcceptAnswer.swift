//
//  AcceptAnswer.swift
//  Hangs
//
//  #255 step 255.5 (players can report a problem with a question): a point for
//  an answer the app did not accept. After a report that says "My answer
//  should have counted", the player may take the point once for that
//  question: `POST /sessions/{id}/questions/{question_id}/accept-answer`.
//

import Foundation

/// The server's answer to a taken point.
nonisolated struct AcceptAnswerResult: Decodable, Equatable, Sendable {
    let result: Evaluation.EvaluationResult
    let selfAccepted: Bool
    /// The quiz score with the point.
    let score: Double
    let answeredCount: Int

    enum CodingKeys: String, CodingKey {
        case result
        case selfAccepted = "self_accepted"
        case score
        case answeredCount = "answered_count"
    }
}

/// When the thank-you carries the "Give me the point" button. Every one of
/// these must hold; the server checks the same things and answers 409
/// otherwise, so this only decides whether the player is offered it at all.
nonisolated enum AcceptAnswerOffer {
    static func applies(
        report: PendingQuestionReport,
        resultQuestionId: String?,
        verdict: Evaluation.EvaluationResult?,
        isDailyChallenge: Bool
    ) -> Bool {
        report.inRoom != true // a game together has its own sheet
            && !isDailyChallenge
            && report.screen == .result
            && resultQuestionId == report.questionId
            && verdict == .incorrect // not skipped, not correct
            && report.reasons.contains(.answerRejected)
    }
}
