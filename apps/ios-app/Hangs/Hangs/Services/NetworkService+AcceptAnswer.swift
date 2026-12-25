//
//  NetworkService+AcceptAnswer.swift
//  Hangs
//
//  #255 step 255.5: the player takes the point for an answer that was not
//  accepted. Shared pipeline (bearer, 401 refresh). 409 = not allowed (not the
//  last graded question, verdict not incorrect, daily challenge); 404 = not
//  the caller's session; both arrive as `serverError`.
//

import Foundation

extension NetworkService {
    func acceptAnswer(sessionId: String, questionId: String) async throws -> AcceptAnswerResult {
        var request = URLRequest(url: baseURL.appendingPathComponent(
            "/api/v1/sessions/\(sessionId)/questions/\(questionId)/accept-answer"
        ))
        request.httpMethod = "POST"
        request.timeoutInterval = 15
        let data = try await performRequestData(request, endpointPath: "/api/v1/sessions/{id}/questions/{question_id}/accept-answer")
        do {
            return try JSONDecoder().decode(AcceptAnswerResult.self, from: data)
        } catch {
            throw NetworkError.decodingError(error)
        }
    }
}
