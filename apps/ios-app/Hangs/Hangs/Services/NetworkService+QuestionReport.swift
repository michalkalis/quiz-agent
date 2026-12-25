//
//  NetworkService+QuestionReport.swift
//  Hangs
//
//  #255: a player's report of a question, on the shared request pipeline
//  (bearer, 401 refresh, `X-App-Version` for the server's build column).
//

import Foundation

extension NetworkService {
    func reportQuestion(_ report: PendingQuestionReport) async throws -> String {
        // #255: a game together reports to the room's route (same body and answer).
        let scope = report.inRoom == true ? "rooms" : "sessions"
        var request = URLRequest(url: baseURL.appendingPathComponent(
            "/api/v1/\(scope)/\(report.sessionId)/questions/\(report.questionId)/report"
        ))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        // Sent from a background queue: a short limit keeps one stuck request
        // from holding the next ones back.
        request.timeoutInterval = 15
        request.httpBody = try JSONEncoder().encode(QuestionReportBody(report))
        let data = try await performRequestData(request, endpointPath: "/api/v1/\(scope)/{id}/questions/{question_id}/report")
        return try JSONDecoder().decode(QuestionReportCreated.self, from: data).id
    }
}

private nonisolated struct QuestionReportBody: Encodable {
    let reasons: [QuestionReportReason]
    let text: String?
    let screen: QuestionReportScreen

    init(_ report: PendingQuestionReport) {
        reasons = report.reasons
        text = report.text
        screen = report.screen
    }
}

private nonisolated struct QuestionReportCreated: Decodable {
    let id: String
}
