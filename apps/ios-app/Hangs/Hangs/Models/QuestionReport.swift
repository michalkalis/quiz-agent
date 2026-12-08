//
//  QuestionReport.swift
//  Hangs
//
//  #255 (players can report a problem with a question): what the app sends
//  to `POST /sessions/{session_id}/questions/{question_id}/report`. The
//  reason keys are the server's `ReportReason` literal in
//  `apps/quiz-agent/app/api/routes/question_reports.py`; the order is the
//  plan's, which is also the order on the sheet.
//

import Foundation

nonisolated enum QuestionReportReason: String, CaseIterable, Codable, Sendable, Identifiable {
    case wrongFact = "wrong_fact"
    case source
    case answerRejected = "answer_rejected"
    case unclear
    case manyAnswers = "many_answers"
    case givesAway = "gives_away"
    case language
    case repeated

    var id: String { rawValue }
}

/// Where the report was sent from (the server's `screen` field).
nonisolated enum QuestionReportScreen: String, Codable, Sendable {
    case question
    case result
}

/// One report waiting on the phone until the server has it. A later report
/// of the same question in the same quiz replaces it (the server keeps one
/// per account and question too), and an unchanged resend gets the same id
/// back, so sending it again is always safe.
nonisolated struct PendingQuestionReport: Codable, Equatable, Sendable {
    let sessionId: String
    let questionId: String
    let reasons: [QuestionReportReason]
    let text: String?
    let screen: QuestionReportScreen
    /// A guest or host in a game together reports to the room's route: then
    /// `sessionId` holds the room id. Optional so reports saved by an older
    /// build still decode (they are quiz reports).
    var inRoom: Bool?

    /// The server caps the text at 500 code points (Python `str` length).
    static let textLimit = 500

    func isSameQuestion(as other: PendingQuestionReport) -> Bool {
        sessionId == other.sessionId && questionId == other.questionId && inRoom == other.inRoom
    }
}
