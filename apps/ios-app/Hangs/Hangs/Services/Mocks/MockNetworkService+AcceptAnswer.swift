//
//  MockNetworkService+AcceptAnswer.swift
//  Hangs
//
//  #255 step 255.5: the accept-answer endpoint on the mock.
//

import Foundation

#if DEBUG
    extension MockNetworkService {
        func acceptAnswer(sessionId: String, questionId: String) async throws -> AcceptAnswerResult {
            acceptAnswerCalls.append((sessionId, questionId))
            try await simulateNetwork(.acceptAnswer)
            if !acceptAnswerErrors.isEmpty { throw acceptAnswerErrors.removeFirst() }
            return acceptAnswerResult
        }
    }
#endif
