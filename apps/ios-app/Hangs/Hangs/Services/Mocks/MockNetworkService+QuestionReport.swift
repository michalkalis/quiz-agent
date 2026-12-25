//
//  MockNetworkService+QuestionReport.swift
//  Hangs
//
//  #255: the question report endpoint on the mock. Like the server, an
//  unchanged resend answers with the same id.
//

import Foundation

#if DEBUG
    extension MockNetworkService {
        func reportQuestion(_ report: PendingQuestionReport) async throws -> String {
            reportQuestionCalls.append(report)
            try await simulateNetwork(.reportQuestion)
            if !reportQuestionErrors.isEmpty { throw reportQuestionErrors.removeFirst() }
            return "report-\(report.sessionId)-\(report.questionId)"
        }
    }
#endif
