//
//  NetworkServiceTests.swift
//  HangsTests
//
//  URLProtocol-stubbed unit tests for NetworkService.
//  All requests are intercepted by StubURLProtocol — no real network activity.
//
//  Deviations from the handoff spec (issue-31-handoff.md Task 2.4):
//  - "audioIntegrity" case does not exist; Content-Length mismatch throws
//    NetworkError.invalidResponse (confirmed in the bespoke downloadAudio).
//  - Since #112 — error-path dedup, every JSON/Void endpoint runs through the
//    one performRequestData pipeline: non-2xx always throws .serverError with
//    the real status code (decoded backend detail when the body carries one,
//    "HTTP <n>" otherwise). The pre-#112 per-endpoint .invalidResponse
//    fallbacks are gone.
//

import Foundation
@testable import Hangs
import os
import Testing

// MARK: - JSON fixtures

// Placed in a nonisolated enum so they can be referenced from @Sendable
// URLProtocol handler closures without actor-isolation warnings.

private nonisolated enum Stubs {
    static let baseURL = "http://test.invalid"

    static let dailyLimitJSON = #"""
    {
      "detail": {
        "error": "daily_limit_reached",
        "questions_used": 10,
        "questions_limit": 10,
        "resets_at": "2026-05-08T00:00:00Z",
        "upgrade_available": true
      }
    }
    """#

    /// #199 — a Trubbo Plus subscriber who spent the month: the server says the
    /// plan they hold is the only one, so there is no upgrade to offer.
    static let allowanceSpentJSON = #"""
    {
      "detail": {
        "error": "quota_limit_reached",
        "questions_used": 1000,
        "questions_limit": 1000,
        "resets_at": "2026-11-01T00:00:00Z",
        "upgrade_available": false
      }
    }
    """#

    static let rateLimitJSON = #"""
    {
      "error": "Rate limit exceeded: 10 per 1 minute"
    }
    """#

    /// #133 1a — the backend's 409 body for a submit the session cannot grade.
    static let questionMismatchJSON = #"""
    {
      "detail": {
        "code": "question_mismatch",
        "current_question_id": "q_042"
      }
    }
    """#

    static let usageInfoJSON = #"""
    {
      "user_id": "user_abc",
      "is_premium": false,
      "questions_used": 3,
      "questions_limit": 10,
      "remaining": 7,
      "resets_at": "2026-05-08T00:00:00Z",
      "subscription_status": "none",
      "credit_balance": 0
    }
    """#
}

// MARK: - NetworkServiceTests

// .serialized prevents tests running in parallel — required because
// StubURLProtocol.handler is a process-wide static.
@Suite("NetworkService — URLProtocol stubs", .serialized)
struct NetworkServiceTests {
    // MARK: Helpers

    private func makeService() -> NetworkService {
        NetworkService(baseURL: Stubs.baseURL, session: StubURLProtocol.makeSession())
    }

    // MARK: 1. 429 → quotaLimitReached (valid body)

    @Test("submitTextInput 429 with valid QuotaLimitErrorWrapper → .quotaLimitReached")
    func quotaLimitReachedValidBody() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data(Stubs.dailyLimitJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false)
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            if case let .quotaLimitReached(detail) = error {
                #expect(detail.error == "daily_limit_reached")
                #expect(detail.questionsUsed == 10)
                #expect(detail.questionsLimit == 10)
                #expect(detail.upgradeAvailable == true)
            } else {
                Issue.record("Expected .quotaLimitReached, got \(error)")
            }
        }
    }

    @Test("429 for a subscriber who spent the allowance carries upgrade_available false to the paywall (#199)")
    func quotaLimitReachedForSubscriberCarriesNoUpgrade() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data(Stubs.allowanceSpentJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false)
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case let .quotaLimitReached(detail) = error else {
                Issue.record("Expected .quotaLimitReached, got \(error)")
                return
            }
            #expect(detail.questionsLimit == 1000)
            #expect(detail.upgradeAvailable == false, "the paywall stops pitching the plan they already hold only if this flag survives decoding")
        }
    }

    // MARK: 2. 429 with malformed body → .serverError(429, "Rate limited")

    @Test("submitTextInput 429 with malformed body → .serverError(429, …)")
    func dailyLimitMalformedBody() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data("garbage".utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false)
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            if case let .serverError(code, _) = error {
                #expect(code == 429)
            } else {
                Issue.record("Expected .serverError(429, …), got \(error)")
            }
        }
    }

    // MARK: 3. downloadAudio Content-Length mismatch → .invalidResponse

    @Test("downloadAudio with Content-Length mismatch → .invalidResponse")
    func downloadAudioContentLengthMismatch() async throws {
        let service = makeService()
        let body = Data(repeating: 0xAA, count: 100)
        let mismatchedLength = body.count + 10 // 110
        StubURLProtocol.handler = { _ in
            (.make(status: 200, headers: ["Content-Length": "\(mismatchedLength)"]), body)
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.downloadAudio(from: "/audio/test.mp3")
            Issue.record("Expected .invalidResponse, got success")
        } catch let error as NetworkError {
            guard case .invalidResponse = error else {
                Issue.record("Expected .invalidResponse, got \(error)"); return
            }
        }
    }

    // MARK: 4. downloadAudio happy path (no Content-Length header)

    @Test("downloadAudio happy path with no Content-Length → returns body data")
    func downloadAudioHappyPath() async throws {
        let service = makeService()
        let expectedData = Data("fake-audio-bytes".utf8)
        StubURLProtocol.handler = { _ in (.make(status: 200), expectedData) }
        defer { StubURLProtocol.handler = nil }

        let result = try await service.downloadAudio(from: "/audio/test.mp3")
        #expect(result == expectedData)
    }

    // MARK: 5. extendSession happy path

    @Test("extendSession 200 → completes without throw")
    func extendSessionHappyPath() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in (.make(status: 200), Data()) }
        defer { StubURLProtocol.handler = nil }

        try await service.extendSession(sessionId: "s1", minutes: 30)
    }

    // MARK: 6. extendSession 5xx → .serverError(500)

    //
    // Since #112 — error-path dedup, all non-2xx responses surface as
    // .serverError carrying the real status code (uniform performRequestData
    // pipeline), so a 500 must map to the "Server error" copy — not the
    // pre-#112 endpoint-local .invalidResponse collapse.

    @Test("extendSession 500 → .serverError(500)")
    func extendSessionServerError() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in (.make(status: 500), Data()) }
        defer { StubURLProtocol.handler = nil }

        do {
            try await service.extendSession(sessionId: "s1", minutes: 30)
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case let .serverError(statusCode, _) = error, statusCode == 500 else {
                Issue.record("Expected .serverError(500), got \(error)"); return
            }
        }
    }

    // MARK: 6b. endSession bodiless 404 → .sessionNotFound

    //
    // The 404 → sessionNotFound remap must hold for ANY 404 — including an
    // edge-proxy / empty-body one that does not decode as ErrorResponse.
    // Pre-#112 endSession checked the raw status before any body decode; the
    // shared pipeline must preserve that unconditional guarantee, otherwise a
    // stale session's end-quiz strands the user on a "Failed to end quiz"
    // banner instead of returning Home (#59.4 semantics).

    @Test("endSession 404 with empty body → .sessionNotFound")
    func endSessionBodiless404() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in (.make(status: 404), Data()) }
        defer { StubURLProtocol.handler = nil }

        do {
            try await service.endSession(sessionId: "s1")
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case .sessionNotFound = error else {
                Issue.record("Expected .sessionNotFound, got \(error)"); return
            }
        }
    }

    // MARK: 7. rateQuestion happy path

    @Test("rateQuestion 200 → completes without throw")
    func rateQuestionHappyPath() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in (.make(status: 200), Data()) }
        defer { StubURLProtocol.handler = nil }

        try await service.rateQuestion(sessionId: "s1", rating: 5)
    }

    // MARK: 8. flagQuestion happy path — verify reason in request body

    /// URLSession sometimes moves httpBody to httpBodyStream before handing
    /// the request to URLProtocol. Reads whichever is present.
    private nonisolated func readBody(from request: URLRequest) -> Data? {
        if let data = request.httpBody { return data }
        guard let stream = request.httpBodyStream else { return nil }
        stream.open()
        defer { stream.close() }
        var data = Data()
        let bufSize = 1024
        let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: bufSize)
        defer { buffer.deallocate() }
        while stream.hasBytesAvailable {
            let n = stream.read(buffer, maxLength: bufSize)
            guard n > 0 else { break }
            data.append(buffer, count: n)
        }
        return data.isEmpty ? nil : data
    }

    @Test("flagQuestion 200 with reason → body contains 'reason' field")
    func flagQuestionWithReason() async throws {
        let service = makeService()

        // OSAllocatedUnfairLock<URLRequest?> is Sendable — safe to capture in
        // the @Sendable URLProtocol handler without nonisolated(unsafe).
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)

        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        try await service.flagQuestion(sessionId: "s1", reason: "incorrect_answer")

        let capturedRequest = try #require(
            captured.withLock { $0 },
            "Expected request to be captured by StubURLProtocol"
        )
        let bodyData = try #require(
            readBody(from: capturedRequest),
            "Expected non-nil body in flagQuestion request"
        )
        let decoded = try JSONSerialization.jsonObject(with: bodyData) as? [String: String]
        #expect(decoded?["reason"] == "incorrect_answer")
    }

    // MARK: 9. getUsage happy path

    @Test("getUsage 200 with valid JSON → returns decoded UsageInfo")
    func getUsageHappyPath() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(Stubs.usageInfoJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        let usage = try await service.getUsage()
        // Identity must be bearer-derived server-side — the client-suppliable
        // /usage/{id} path read a different account than purchases landed on
        // (#96 P1), so the path itself is the regression surface.
        let request = try #require(captured.withLock { $0 })
        #expect(request.url?.path.hasSuffix("/usage/me") == true)
        #expect(usage.userId == "user_abc")
        #expect(usage.questionsUsed == 3)
        #expect(usage.questionsLimit == 10)
        #expect(usage.isPremium == false)
        #expect(usage.resetsAt == "2026-05-08T00:00:00Z")
    }

    // MARK: 9b. Analytics batch (#51)

    /// WHY: the server attributes every analytics row to the build from
    /// `X-App-Version` (TestFlight noise is filtered on it) and stores only the
    /// allowlisted body shape — a missing header or a renamed field loses data
    /// silently.
    @Test("postAnalyticsEvents posts the batch with X-App-Version")
    func postAnalyticsEventsShape() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(#"{"accepted": 1, "dropped": 0}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        try await service.postAnalyticsEvents(AnalyticsBatch(events: [AnalyticsBatch.Event(
            name: "paywall_viewed", occurredAt: Date(), sessionId: nil, properties: ["source": .string("home")]
        )]))

        let request = try #require(captured.withLock { $0 })
        #expect(request.httpMethod == "POST")
        #expect(request.url?.path == "/api/v1/analytics/events")
        #expect(request.value(forHTTPHeaderField: "X-App-Version") == NetworkService.appVersion)
        #expect(NetworkService.appVersion.contains(" ("), "<short version> (<build>)")
        let body = try #require(readBody(from: request))
        let json = try #require(JSONSerialization.jsonObject(with: body) as? [String: Any])
        let event = try #require((json["events"] as? [[String: Any]])?.first)
        #expect(event["name"] as? String == "paywall_viewed")
        #expect((event["properties"] as? [String: String])?["source"] == "home")
    }

    // MARK: 10. getUsage decode failure

    @Test("getUsage 200 with malformed JSON → throws DecodingError")
    func getUsageDecodeFailure() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in (.make(status: 200), Data("not json".utf8)) }
        defer { StubURLProtocol.handler = nil }

        // getUsage propagates JSONDecoder errors directly as DecodingError,
        // NOT wrapped in NetworkError.decodingError.
        await #expect(throws: (any Error).self) {
            _ = try await service.getUsage()
        }
    }

    // MARK: 11. Bearer attached + 401 → single-flight refresh → retry (#60.8)

    //
    // With an AuthService wired, every request carries `Authorization: Bearer
    // <access>`. A 401 must trigger exactly one refresh and one retry that
    // carries the *new* bearer. Uses a stub AuthService so this isolates
    // NetworkService's retry logic from the real bootstrap/refresh flow.

    @Test("401 → refresh → retry carries new bearer and succeeds")
    func unauthorizedTriggersRefreshAndRetry() async throws {
        let auth = StubAuthService(initialToken: "stale", refreshedToken: "fresh")
        let service = NetworkService(
            baseURL: Stubs.baseURL,
            session: StubURLProtocol.makeSession(),
            authService: auth
        )

        // Record the bearer seen on each request; 401 for "stale", 200 for "fresh".
        let seen = OSAllocatedUnfairLock<[String]>(initialState: [])
        StubURLProtocol.handler = { req in
            let bearer = req.value(forHTTPHeaderField: "Authorization") ?? ""
            seen.withLock { $0.append(bearer) }
            if bearer == "Bearer fresh" {
                return (.make(status: 200), Data(Stubs.usageInfoJSON.utf8))
            }
            return (.make(status: 401), Data())
        }
        defer { StubURLProtocol.handler = nil }

        let usage = try await service.getUsage()
        #expect(usage.userId == "user_abc")

        let bearers = seen.withLock { $0 }
        #expect(bearers == ["Bearer stale", "Bearer fresh"])
        let refreshes = await auth.refreshCallCount()
        #expect(refreshes == 1)
    }

    // MARK: 12. No authService → no Authorization header (grace path)

    @Test("no authService → request carries no Authorization header")
    func noAuthServiceSendsNoBearer() async throws {
        let service = makeService() // built without authService
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(Stubs.usageInfoJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        _ = try await service.getUsage()
        let request = try #require(captured.withLock { $0 })
        #expect(request.value(forHTTPHeaderField: "Authorization") == nil)
    }

    // MARK: 13. downloadAudio carries the bearer

    //
    // Regression guard for the silent question-TTS outage: the audio routes are
    // auth-gated (require_auth_or_grace) and hard-401 with the grace flag off,
    // so a bearer-less download means no question audio ever plays. downloadAudio
    // must go through the same authorized path as every other endpoint.

    @Test("downloadAudio attaches Authorization bearer")
    func downloadAudioAttachesBearer() async throws {
        let auth = StubAuthService(initialToken: "tok", refreshedToken: "fresh")
        let service = NetworkService(
            baseURL: Stubs.baseURL,
            session: StubURLProtocol.makeSession(),
            authService: auth
        )
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data("fake-audio-bytes".utf8))
        }
        defer { StubURLProtocol.handler = nil }

        _ = try await service.downloadAudio(from: "/api/v1/sessions/s1/question/audio")

        let request = try #require(captured.withLock { $0 })
        #expect(request.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
    }

    // MARK: 14. downloadAudio 401 → refresh → retry (same seam as other endpoints)

    @Test("downloadAudio 401 → refresh → retry carries new bearer and succeeds")
    func downloadAudioRefreshesOn401() async throws {
        let auth = StubAuthService(initialToken: "stale", refreshedToken: "fresh")
        let service = NetworkService(
            baseURL: Stubs.baseURL,
            session: StubURLProtocol.makeSession(),
            authService: auth
        )
        let expectedData = Data("fake-audio-bytes".utf8)
        StubURLProtocol.handler = { req in
            if req.value(forHTTPHeaderField: "Authorization") == "Bearer fresh" {
                return (.make(status: 200), expectedData)
            }
            return (.make(status: 401), Data())
        }
        defer { StubURLProtocol.handler = nil }

        let result = try await service.downloadAudio(from: "/api/v1/sessions/s1/question/audio")
        #expect(result == expectedData)
        let refreshes = await auth.refreshCallCount()
        #expect(refreshes == 1)
    }

    // MARK: 15. createSession 429 + quota body → .quotaLimitReached

    //
    // createSession previously had NO 429 handling at all — a real 429 there
    // threw .invalidResponse unconditionally. #112 decision 2: routing it
    // through the generic gives it the same body-discriminated parse as
    // startQuiz/submitTextInput/submitVoiceAnswer. Pins that a quota-shaped
    // 429 body now correctly maps to the paywall path here too.

    @Test("createSession 429 with valid QuotaLimitErrorWrapper → .quotaLimitReached")
    func createSessionQuotaLimitReached() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data(Stubs.dailyLimitJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.createSession()
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case .quotaLimitReached = error else {
                Issue.record("Expected .quotaLimitReached, got \(error)")
                return
            }
        }
    }

    // MARK: 16. createSession 429 + non-quota rate-limit body → .serverError(429, …), NOT .quotaLimitReached

    //
    // createSession's only real-world 429 is the @limiter.limit("10/minute")
    // request rate-limit (sessions.py:75) — its body never carries a
    // QuotaLimitError wrapper. Guards against a false-positive paywall
    // trigger: a plain rate-limit body must fall through to .serverError,
    // never .quotaLimitReached.

    @Test("createSession 429 with non-quota rate-limit body → .serverError(429, …), not .quotaLimitReached")
    func createSessionRateLimitDoesNotFalseTriggerPaywall() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data(Stubs.rateLimitJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.createSession()
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            if case let .serverError(code, _) = error {
                #expect(code == 429)
            } else {
                Issue.record("Expected .serverError(429, …), got \(error)")
            }
        }
    }

    // MARK: 17. #133 1a — question-scoped submit: the id must reach the wire

    //
    // These pin the WIRE FORMAT, because the money invariant lives on the server:
    // it can only replay-instead-of-double-charge a re-sent answer if it is told
    // which question the answer belongs to. Drop the id anywhere in the request
    // builder and the backend silently falls back to the legacy behaviour —
    // grading the retry against the next, unseen question. The two routes take it
    // differently on purpose (multipart body vs JSON body), so both are pinned.

    @Test("submitVoiceAnswer sends question_id as a URL query param")
    func voiceSubmitCarriesQuestionIdInQuery() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(Stubs.questionMismatchJSON.utf8)) // body irrelevant; decode may fail
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitVoiceAnswer(
            sessionId: "s1",
            audioData: Data([0x1, 0x2]),
            fileName: "answer.m4a",
            questionId: "q_001"
        )

        let request = try #require(captured.withLock { $0 })
        let url = try #require(request.url)
        let components = try #require(URLComponents(url: url, resolvingAgainstBaseURL: false))
        #expect(components.queryItems?.first { $0.name == "question_id" }?.value == "q_001")
    }

    @Test("submitVoiceAnswer omits question_id when none is given (legacy path)")
    func voiceSubmitOmitsQuestionIdWhenNil() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitVoiceAnswer(sessionId: "s1", audioData: Data([0x1]), fileName: "answer.m4a")

        let request = try #require(captured.withLock { $0 })
        #expect(request.url?.query == nil)
    }

    // #204.2: the rejected transcripts ride as their own form part. Lost on
    // the wire, the backend re-grades the very transcript the player rejected.
    @Test("submitVoiceAnswer sends rejected_transcripts as a JSON-array form field")
    func voiceSubmitCarriesRejectedTranscripts() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitVoiceAnswer(
            sessionId: "s1", audioData: Data([0x1]), fileName: "answer.wav",
            questionId: "q_001", rejectedTranscripts: ["mokrá", "\"quoted\""]
        )

        let request = try #require(captured.withLock { $0 })
        let body = try #require(readBody(from: request).flatMap { String(data: $0, encoding: .utf8) })
        let part = try #require(body.components(separatedBy: "name=\"rejected_transcripts\"\r\n\r\n").last)
        let json = try #require(part.components(separatedBy: "\r\n--").first)
        let decoded = try JSONDecoder().decode([String].self, from: Data(json.utf8))
        #expect(decoded == ["mokrá", "\"quoted\""], "the backend parses this field as JSON — quotes and diacritics must survive")
    }

    @Test("submitVoiceAnswer leaves rejected_transcripts out when there are none")
    func voiceSubmitOmitsEmptyRejectedTranscripts() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitVoiceAnswer(sessionId: "s1", audioData: Data([0x1]), fileName: "answer.wav", questionId: "q_001")

        let request = try #require(captured.withLock { $0 })
        let body = try #require(readBody(from: request))
        #expect(
            body.range(of: Data("rejected_transcripts".utf8)) == nil,
            "a first attempt is today's request, byte for byte"
        )
    }

    @Test("submitTextInput sends question_id in the JSON body")
    func textSubmitCarriesQuestionIdInBody() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false, questionId: "q_001")

        let request = try #require(captured.withLock { $0 })
        let bodyData = try #require(readBody(from: request), "Expected a JSON body on submitTextInput")
        let decoded = try JSONSerialization.jsonObject(with: bodyData) as? [String: String]
        #expect(decoded?["input"] == "Paris")
        #expect(decoded?["question_id"] == "q_001")
    }

    @Test("submitTextInput omits question_id when none is given (legacy path)")
    func textSubmitOmitsQuestionIdWhenNil() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data())
        }
        defer { StubURLProtocol.handler = nil }

        _ = try? await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false)

        let request = try #require(captured.withLock { $0 })
        let bodyData = try #require(readBody(from: request))
        let decoded = try JSONSerialization.jsonObject(with: bodyData) as? [String: String]
        #expect(decoded?.keys.contains("question_id") == false)
    }

    // MARK: 18. #133 1a — 409 question_mismatch decode

    //
    // The 409 must arrive at the ViewModel as its OWN case, not as a generic
    // .serverError: it is the one submit failure that must never be retried and
    // whose recovery is a new session rather than "try again".

    @Test("409 question_mismatch body → .questionMismatch carrying the server's current id")
    func questionMismatch409Decodes() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 409), Data(Stubs.questionMismatchJSON.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false, questionId: "q_001")
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case let .questionMismatch(currentQuestionId) = error else {
                Issue.record("Expected .questionMismatch, got \(error)"); return
            }
            #expect(currentQuestionId == "q_042")
        }
    }

    /// Body-discriminated, exactly like the 429 quota parse: an unrelated 409
    /// (or a future one with a different code) must NOT be mistaken for a
    /// question mismatch and steer the user to "start a new game".
    @Test("409 without the question_mismatch code → .serverError(409, …)")
    func unrelated409StaysServerError() async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 409), Data(#"{"detail": "some other conflict"}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            _ = try await service.submitTextInput(sessionId: "s1", input: "Paris", audio: false, questionId: "q_001")
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case let .serverError(code, _) = error, code == 409 else {
                Issue.record("Expected .serverError(409, …), got \(error)"); return
            }
        }
    }

    // MARK: 19. #193 task 193.12 — the transport never retries a 5xx on its own

    /// The deploy-restart retry is opt-in at idempotent call sites
    /// (`TransientRetry`: question-scoped submits, skip, quiz start). A blanket
    /// retry down here would re-send non-idempotent writes too — a second
    /// feedback report, a second flag — so a 503 must surface after ONE request.
    @Test("a 503 on a non-idempotent write is sent exactly once")
    func transportDoesNotRetry503() async throws {
        let service = makeService()
        let requests = OSAllocatedUnfairLock<Int>(initialState: 0)
        StubURLProtocol.handler = { _ in
            requests.withLock { $0 += 1 }
            return (.make(status: 503), Data(#"{"detail": "restarting"}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        do {
            try await service.submitFeedback(message: "hi", metadataJSON: nil, appVersion: nil, screenshotPNG: nil, audioWAV: nil, logsText: nil)
            Issue.record("Expected throw, got success")
        } catch let error as NetworkError {
            guard case let .serverError(code, _) = error, code == 503 else {
                Issue.record("Expected .serverError(503, …), got \(error)"); return
            }
        }
        #expect(requests.withLock { $0 } == 1, "the transport must not re-send a non-idempotent write")
    }
}

// MARK: - #255 question report

extension NetworkServiceTests {
    /// WHY: the server takes exactly these fields; an unknown or missing one
    /// is a 422, and a 422 drops the report on the phone.
    @Test("reportQuestion posts reasons and screen to the question's path, returns the id")
    func reportQuestionBody() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(#"{"id":"r-1"}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        let id = try await service.reportQuestion(PendingQuestionReport(
            sessionId: "s1", questionId: "q9", reasons: [.wrongFact, .repeated], text: nil, screen: .result
        ))

        #expect(id == "r-1")
        let request = try #require(captured.withLock { $0 })
        #expect(request.httpMethod == "POST")
        #expect(request.url?.path.hasSuffix("/api/v1/sessions/s1/questions/q9/report") == true)
        let body = try #require(readBody(from: request))
        let json = try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
        #expect(json["reasons"] as? [String] == ["wrong_fact", "repeated"])
        #expect(json["screen"] as? String == "result")
        #expect(json["text"] == nil, "no note = no text field")
    }

    /// WHY: a guest's report must reach the room route (the quiz route would
    /// 404 for a guest, who has no session); the body stays the same.
    @Test("a room report posts to the room's route with the same body")
    func reportQuestionInRoom() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(#"{"id":"r-2"}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        let id = try await service.reportQuestion(PendingQuestionReport(
            sessionId: "room7", questionId: "q9", reasons: [.unclear], text: nil, screen: .question, inRoom: true
        ))

        #expect(id == "r-2")
        let request = try #require(captured.withLock { $0 })
        #expect(request.url?.path.hasSuffix("/api/v1/rooms/room7/questions/q9/report") == true)
        let body = try #require(readBody(from: request))
        let json = try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
        #expect(json["reasons"] as? [String] == ["unclear"])
        #expect(json["inRoom"] == nil && json["in_room"] == nil, "routing is not part of the body")
    }

    /// WHY: founder decision 2026-12-03: a report with no reason just flags
    /// the question. The server's `reasons` field is required (PR #1097
    /// allows it empty), so the body must carry `"reasons": []`, never drop it.
    @Test("a bare flag posts an empty reasons list")
    func reportQuestionEmptyReasons() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(#"{"id":"r-2"}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        _ = try await service.reportQuestion(PendingQuestionReport(
            sessionId: "s1", questionId: "q9", reasons: [], text: nil, screen: .question
        ))

        let request = try #require(captured.withLock { $0 })
        let body = try #require(readBody(from: request))
        let json = try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
        #expect(json["reasons"] as? [String] == [])
    }

    /// WHY: the two report limits lead to different things on the phone
    /// (daily: drop and say so; minute: keep for later), so the app must
    /// tell them apart by the server's code.
    @Test("a report limit 429 becomes reportLimit with the right kind", arguments: [
        ("report_limit_daily", true), ("report_limit_minute", false),
    ])
    func reportLimit(code: String, daily: Bool) async throws {
        let service = makeService()
        StubURLProtocol.handler = { _ in
            (.make(status: 429), Data(#"{"detail":{"code":"\#(code)","message":"x"}}"#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        await #expect {
            _ = try await service.reportQuestion(PendingQuestionReport(
                sessionId: "s1", questionId: "q1", reasons: [.unclear], text: "x", screen: .question
            ))
        } throws: { error in
            guard case let NetworkError.reportLimit(isDaily) = error else { return false }
            return isDaily == daily
        }
    }
}

extension NetworkServiceTests {
    /// WHY: a clip without a licence link or a change comes with nulls (or
    /// without the keys); one such author must not empty the whole list.
    @Test("soundCredits reads the authors from its path, optional fields included")
    func soundCredits() async throws {
        let service = makeService()
        let captured = OSAllocatedUnfairLock<URLRequest?>(initialState: nil)
        StubURLProtocol.handler = { req in
            captured.withLock { $0 = req }
            return (.make(status: 200), Data(#"""
            {"credits":[
              {"author":"About Zoos","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/","source_page":"https://example.org/jaguar","changes":"shortened"},
              {"author":"NOAA","license":"Public domain","license_url":null,"source_page":"https://example.org/whale"}
            ]}
            """#.utf8))
        }
        defer { StubURLProtocol.handler = nil }

        let credits = try await service.soundCredits().credits

        #expect(captured.withLock { $0 }?.url?.path == "/api/v1/sound-credits")
        #expect(credits.map(\.author) == ["About Zoos", "NOAA"])
        #expect(credits.map(\.sourcePage) == ["https://example.org/jaguar", "https://example.org/whale"])
        #expect(credits.map(\.changes) == ["shortened", nil])
    }
}

// MARK: - StubAuthService

/// Deterministic AuthService for NetworkService retry tests: hands out a fixed
/// access token, then a fixed refreshed token, counting refresh calls.
private actor StubAuthService: AuthServiceProtocol {
    private let initialToken: String
    private let refreshedToken: String
    private var refreshes = 0

    init(initialToken: String, refreshedToken: String) {
        self.initialToken = initialToken
        self.refreshedToken = refreshedToken
    }

    func accessToken() async -> String? { initialToken }

    func refreshedAccessToken(replacing _: String) async -> String? {
        refreshes += 1
        return refreshedToken
    }

    func refreshCallCount() -> Int { refreshes }
}
