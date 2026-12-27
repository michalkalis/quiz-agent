//
//  NetworkService.swift
//  Hangs
//
//  REST API client for Quiz Agent backend
//  Actor-based for thread-safe networking
//

@preconcurrency import Foundation
import os
import Sentry

/// Protocol for network operations
protocol NetworkServiceProtocol: Sendable {
    /// `ageBand` (#236): a family round of that band; `categories` then holds
    /// its one `family-*` topic. Nil = an ordinary quiz (the key is left out).
    func createSession(maxQuestions: Int, difficulty: String, language: String, categories: [String], userId: String?, includeImages: Bool, includeSounds: Bool, skipLocalQuestions: Bool, packId: String?, ageBand: String?) async throws -> QuizSession
    /// #236: `GET /family/topics?language=` — per band the topics with a whole
    /// round in that language for this build's channel; empty with the switch off.
    func familyTopics(language: String) async throws -> FamilyTopicsResponse
    /// #242: `GET /categories/extra?language=` — the free rotating categories
    /// on offer now (empty while the server switch is off).
    func extraCategories(language: String) async throws -> ExtraCategoriesResponse
    /// #174: how many unseen questions this configuration still has, asked
    /// BEFORE the session is created. Read-only and cheap (one COUNT server
    /// side) so it can sit on the tap-to-start path.
    func questionAvailability(requestedCount: Int, difficulty: String, language: String, categories: [String], includeImages: Bool, skipLocalQuestions: Bool, excludedQuestionIds: [String]) async throws -> QuestionAvailability
    func startQuiz(sessionId: String, excludedQuestionIds: [String]) async throws -> QuizResponse
    /// `questionId` (#133 1a) is the id of the question the submission answers —
    /// pass it on EVERY submit. The backend then replays an already-graded
    /// submission (or re-grades that same question when the text changed, the
    /// edited-transcript case) instead of scoring the answer against the next,
    /// unseen question and burning a second freemium question. An id the session
    /// cannot grade comes back as `NetworkError.questionMismatch`; `nil` selects
    /// the legacy, un-scoped behaviour.
    /// `rejectedTranscripts` (#204.2): what the player already rejected on this
    /// question, sent as the `rejected_transcripts` form field (JSON array);
    /// empty = the field is left out (today's request).
    /// `readBack` (#208.3): ask the server to synthesize the "you said" read-back
    /// while it grades and return it as `QuizResponse.readBack`. Send it only
    /// when the read-back will be played (not muted).
    func submitVoiceAnswer(sessionId: String, audioData: Data, fileName: String, questionId: String?, rejectedTranscripts: [String], readBack: Bool) async throws -> QuizResponse
    func submitTextInput(sessionId: String, input: String, audio: Bool, questionId: String?) async throws -> QuizResponse
    /// #182: fetch the next question of a custom pack that was still generating
    /// when the previous answer was graded (`QuizResponse.awaitingQuestion`).
    /// The server long-polls ~8 s and answers with the same shape as `/start`:
    /// a question, `awaitingQuestion` again (call back in ~1 s), or a finished
    /// session. Idempotent — an already-active question is returned, never skipped.
    func nextQuestion(sessionId: String, audio: Bool) async throws -> QuizResponse
    /// In-app beta feedback (#109): multipart POST to `/feedback`. `message` is
    /// required; `metadataJSON`, `appVersion`, `screenshotPNG`, `audioWAV`, and
    /// `logsText` are optional attachments. `audioWAV` is the dictation recording
    /// (16 kHz mono PCM WAV) kept as a fallback when the transcript is wrong. Auth
    /// = same bearer as every other write path.
    func submitFeedback(message: String, metadataJSON: String?, appVersion: String?, screenshotPNG: Data?, audioWAV: Data?, logsText: String?) async throws
    func downloadAudio(from urlString: String) async throws -> Data
    /// #132 E: generic TTS (`POST /tts/synthesize`) for the recap narration —
    /// speaks arbitrary already-translated text. The server caps `text` at
    /// 1000 chars per call; callers chunk longer narrations.
    /// `language` = the quiz language: the backend spells digits out in it, so a
    /// bare "366" read back in a Slovak quiz is not spoken in English.
    func synthesizeSpeech(text: String, language: String?) async throws -> Data
    func endSession(sessionId: String) async throws
    func extendSession(sessionId: String, minutes: Int) async throws
    func rateQuestion(sessionId: String, rating: Int) async throws
    func flagQuestion(sessionId: String, reason: String?) async throws
    /// #208.8: `POST /voice/dictation` — a dictated clip (16-bit mono WAV) in,
    /// its text out (empty when nothing intelligible was heard). Used by the
    /// feedback, rating and pack-prompt dictation; the server runs OpenAI STT.
    func transcribeDictation(audioWAV: Data, language: String) async throws -> String
    /// `GET /usage/me` — the backend derives the subject from the bearer, the
    /// same identity every write path (sessions, RC webhook grants, sync) is
    /// keyed on. Never pass a client-side id here: reading usage under the
    /// local deviceId while purchases land under the auth subject is exactly
    /// how paid state could never show up (#96 P1).
    func getUsage() async throws -> UsageInfo
    /// Purchase→webhook propagation bridge (issue #93): one-shot RC REST pull,
    /// called immediately after a successful SDK purchase, before re-fetching
    /// `/usage` — otherwise a just-paid user can still hit the 429 gate until
    /// the webhook mirror catches up.
    func syncEntitlements() async throws
    /// #51: one batch of client analytics events. Callers fire and forget —
    /// a failure is theirs to drop, never to surface.
    func postAnalyticsEvents(_ batch: AnalyticsBatch) async throws
    /// #205: `GET /daily-challenge` — played or not, and the live crowd
    /// numbers. `date` is the device's local calendar date (`YYYY-MM-DD`),
    /// `language` the quiz language. 404 while the server switch is off.
    func fetchDailyChallenge(date: String, language: String) async throws -> DailyChallengeState
    /// #205: `POST /daily-challenge/start` — a session to play through the
    /// usual `/sessions/{id}/start`, or no session when today's challenge is
    /// already played (the state then carries the result).
    func startDailyChallenge(date: String, language: String) async throws -> DailyStartResult
    /// #232: `POST /shared-quizzes` — a link to the caller's finished quiz
    /// (`sessionId`) or finished pack (`packId`). `displayName` is the name the
    /// comparison shows (the one from a game together), nil = "Player N".
    func createSharedQuiz(sessionId: String?, packId: String?, displayName: String?) async throws -> SharedQuizCreated
    /// #232: `POST /shared-quizzes/{token}/start` — the friend's session.
    func startSharedQuiz(token: String, displayName: String?) async throws -> SharedQuizStart
    /// #232: `GET /shared-quizzes/{token}/results` — the comparison as the
    /// server filters it for this viewer.
    func sharedQuizResults(token: String) async throws -> SharedQuizResults
    /// #239: `GET /daily-challenge/crew` — everyone the player swapped a
    /// daily link with, by rarity points this week. Empty = no crew yet.
    func fetchDailyCrew(date: String, language: String) async throws -> DailyCrew
    /// #239: `DELETE /daily-challenge/crew/{member_id}` — both stop seeing
    /// each other in the table.
    func removeDailyCrewMember(memberId: String) async throws
    /// #255: `POST /sessions/{id}/questions/{question_id}/report`. Returns the
    /// report id (the same one for an unchanged resend). 404 = not this
    /// player's quiz or not a question of it; 429 = `reportLimit`.
    func reportQuestion(_ report: PendingQuestionReport) async throws -> String
    /// #255 step 255.5: `POST /sessions/{id}/questions/{question_id}/accept-answer`,
    /// no body. 409 = the point cannot be given; 404 = not this player's quiz.
    func acceptAnswer(sessionId: String, questionId: String) async throws -> AcceptAnswerResult
    /// #267: `GET /sound-credits`, who made the clips we borrowed.
    func soundCredits() async throws -> SoundCreditsResponse
}

/// #232/#239: test doubles that never share answer like the server with the switch off.
extension NetworkServiceProtocol {
    /// #236: like the server with the switch off.
    func familyTopics(language _: String) async throws -> FamilyTopicsResponse {
        FamilyTopicsResponse(bands: [])
    }

    /// #242: like the server with the switch off.
    func extraCategories(language _: String) async throws -> ExtraCategoriesResponse {
        ExtraCategoriesResponse(categories: [])
    }

    func createSharedQuiz(sessionId _: String?, packId _: String?, displayName _: String?) async throws -> SharedQuizCreated {
        throw NetworkError.sharedQuizUnavailable(.notFound)
    }

    func startSharedQuiz(token _: String, displayName _: String?) async throws -> SharedQuizStart {
        throw NetworkError.sharedQuizUnavailable(.notFound)
    }

    func sharedQuizResults(token _: String) async throws -> SharedQuizResults {
        throw NetworkError.sharedQuizUnavailable(.notFound)
    }

    /// #239: like the server with the daily challenge off.
    func fetchDailyCrew(date _: String, language _: String) async throws -> DailyCrew {
        throw NetworkError.serverError(statusCode: 404, message: "Daily challenge is off")
    }

    func removeDailyCrewMember(memberId _: String) async throws {
        throw NetworkError.serverError(statusCode: 404, message: "Daily challenge is off")
    }

    /// #255: like a server without the report endpoint.
    func reportQuestion(_: PendingQuestionReport) async throws -> String {
        throw NetworkError.serverError(statusCode: 404, message: "Not Found")
    }

    /// #255 step 255.5: like a server without the accept-answer endpoint.
    func acceptAnswer(sessionId _: String, questionId _: String) async throws -> AcceptAnswerResult {
        throw NetworkError.serverError(statusCode: 404, message: "Not Found")
    }

    /// #267: like a server without the list of sound authors.
    func soundCredits() async throws -> SoundCreditsResponse {
        throw NetworkError.serverError(statusCode: 404, message: "Not Found")
    }
}

/// Thread-safe network service using Swift 6 actor
actor NetworkService: NetworkServiceProtocol {
    /// `X-Client-Capabilities` sent on session create (#185 track G): coded
    /// "say it again" 400s, and question audio that reads the option labels.
    /// `voice-allowance` (2026-11-21): this build handles the 429
    /// `voice_limit_reached`, so the server may refuse a voice answer once the
    /// free voice answers are used up.
    nonisolated static let clientCapabilities = "answer-codes, option-labels, voice-allowance"

    /// `X-App-Version` on every request (#51), "<short version> (<build>)", so
    /// the server's analytics events carry the build that caused them.
    nonisolated static let appVersion: String = {
        let info = Bundle.main.infoDictionary
        let version = info?["CFBundleShortVersionString"] as? String ?? "0.0.0"
        let build = info?["CFBundleVersion"] as? String ?? "0"
        return "\(version) (\(build))"
    }()

    let baseURL: URL
    private let session: URLSession
    /// Server-trusted anonymous identity (#60). When present, every request
    /// carries `Authorization: Bearer <access>` and a 401 triggers a
    /// single-flight refresh + one retry. Nil in tests / before wiring → the
    /// request still goes out unauthenticated (legacy `user_id` grace path).
    private let authService: AuthServiceProtocol?

    init(baseURL: String = Config.apiBaseURL, session: URLSession? = nil, authService: AuthServiceProtocol? = nil) {
        guard let url = URL(string: baseURL) else {
            fatalError("NetworkService: invalid baseURL '\(baseURL)' — check Config.apiBaseURL")
        }
        self.baseURL = url
        self.authService = authService

        if let session {
            self.session = session
        } else {
            let config = URLSessionConfiguration.default
            config.timeoutIntervalForRequest = 30
            config.timeoutIntervalForResource = 60
            self.session = URLSession(configuration: config)
        }
    }

    // MARK: - Authorized Request Helper

    /// Send a request with the anonymous bearer attached (when auth is wired).
    /// On a 401 it refreshes once (single-flight, deduped in `AuthService`),
    /// re-attaches the new bearer, and retries exactly once. Falls through to a
    /// plain send when no `authService` is present or no token is available, so
    /// the legacy `user_id` grace path keeps working through the staged rollout.
    private func sendAuthorized(_ request: URLRequest) async throws -> (Data, URLResponse) {
        var req = request
        req.setValue(Self.appVersion, forHTTPHeaderField: "X-App-Version")
        guard let authService else {
            return try await session.data(for: req)
        }

        let token = await authService.accessToken()
        if let token {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        let (data, response) = try await session.data(for: req)

        // Only retry on a 401 that followed a bearer we actually sent.
        guard let http = response as? HTTPURLResponse, http.statusCode == 401, let token else {
            return (data, response)
        }
        guard let fresh = await authService.refreshedAccessToken(replacing: token) else {
            return (data, response) // refresh unavailable → surface the 401
        }
        req.setValue("Bearer \(fresh)", forHTTPHeaderField: "Authorization")
        return try await session.data(for: req)
    }

    // MARK: - Sentry Breadcrumb Helpers (metadata only — no request/response bodies)

    private nonisolated func breadcrumbRequest(method: String, endpoint: String) {
        let crumb = Breadcrumb(level: .info, category: "network.request")
        crumb.message = "\(method) \(endpoint)"
        crumb.setData(["method": method, "endpoint": endpoint])
        SentryBreadcrumb.add(crumb)
    }

    private nonisolated func breadcrumbResponse(endpoint: String, status: Int, bytes: Int) {
        let level: SentryLevel = (200 ... 299).contains(status) ? .info : .warning
        let crumb = Breadcrumb(level: level, category: "network.response")
        crumb.message = "HTTP \(status) \(endpoint) (\(bytes)B)"
        crumb.setData(["status": status, "bytes": bytes, "endpoint": endpoint])
        SentryBreadcrumb.add(crumb)
    }

    private nonisolated func logHTTPError(endpoint: String, status: Int, code: String? = nil, detail: String? = nil) {
        // Response body is NOT included — may contain user-generated data (an
        // `mcq_unmatched` carries the transcript). #189: the server's error code
        // and plain-string detail are server-constructed, and without them the
        // TF 2026-09-29 log showed only "400" for a session that had ended.
        var attributes: [String: Any] = [
            "status": status,
            "endpoint": endpoint,
        ]
        if let code { attributes["code"] = code }
        if let detail { attributes["detail"] = detail }
        SentryLog.error("HTTP error", category: .network, attributes: attributes)
    }

    // MARK: - Generic Request Pipeline

    //
    // The shared middle every endpoint used to hand-roll: breadcrumb → send
    // with bearer/401-retry → HTTPURLResponse guard → body-discriminated 429
    // parse (QuotaLimitErrorWrapper → .quotaLimitReached; else
    // .serverError(429, "Rate limited")) → non-2xx ErrorResponse decode.
    //
    // Returns raw `Data` rather than decoding — callers own their own decode
    // (MainActor iso8601 for createSession/startQuiz/submitVoiceAnswer/
    // submitTextInput; plain decode for getUsage/transcribeDictation) so this
    // stays off the main actor and no decode is dragged onto it implicitly.

    func performRequestData(_ request: URLRequest, endpointPath: String) async throws -> Data {
        breadcrumbRequest(method: request.httpMethod ?? "?", endpoint: endpointPath)

        let (data, response) = try await sendAuthorized(request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw NetworkError.invalidResponse
        }
        breadcrumbResponse(endpoint: endpointPath, status: httpResponse.statusCode, bytes: data.count)

        // Handle 429 daily limit reached
        if httpResponse.statusCode == 429 {
            logHTTPError(endpoint: endpointPath, status: 429)
            // 2026-11-21: the free voice answers are used up. Not the quota:
            // the question stays open for a typed or tapped answer.
            if let voiceLimit = try? JSONDecoder().decode(VoiceLimitErrorWrapper.self, from: data),
               voiceLimit.detail.code == VoiceLimitError.reachedCode
            {
                throw NetworkError.voiceLimitReached(voiceLimit.detail)
            }
            if let limitError = try? JSONDecoder().decode(QuotaLimitErrorWrapper.self, from: data) {
                throw NetworkError.quotaLimitReached(limitError.detail)
            }
            // #255: the per-account report limits (a minute, a day).
            if let coded = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data),
               coded.detail.code.hasPrefix("report_limit_")
            {
                throw NetworkError.reportLimit(daily: coded.detail.code == "report_limit_daily")
            }
            throw NetworkError.serverError(statusCode: 429, message: "Rate limited")
        }

        // #133 1a: question-scoped submit rejected — the client is a whole question
        // out of step, so the server graded nothing. Body-discriminated like the 429
        // above: a 409 that does NOT carry `question_mismatch` falls through to the
        // generic .serverError(409, …) below.
        if httpResponse.statusCode == 409,
           let mismatch = try? JSONDecoder().decode(QuestionMismatchWrapper.self, from: data),
           mismatch.detail.code == "question_mismatch"
        {
            logHTTPError(endpoint: endpointPath, status: 409, code: mismatch.detail.code)
            throw NetworkError.questionMismatch(currentQuestionId: mismatch.detail.currentQuestionId)
        }

        // #185 track G: a coded "say it again" 400 (the session declared
        // `answer-codes`). Nothing was graded or charged; the caller asks again.
        if httpResponse.statusCode == 400,
           let retry = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data),
           let code = AnswerRetryCode(rawValue: retry.detail.code)
        {
            logHTTPError(endpoint: endpointPath, status: 400, code: retry.detail.code)
            throw NetworkError.answerNotCaptured(code: code, heard: retry.detail.heard)
        }

        // #189: the set already ended server-side — the caller ends into the
        // results instead of asking again or showing a submit failure.
        if httpResponse.statusCode == 400,
           let coded = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data),
           coded.detail.code == "session_finished"
        {
            logHTTPError(endpoint: endpointPath, status: 400, code: coded.detail.code)
            throw NetworkError.sessionFinished
        }

        // #200: a pack start found nothing this phone has not played yet. An
        // expected end of the pack, not a fault: the start offers it again.
        if httpResponse.statusCode == 409,
           let coded = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data),
           coded.detail.code == "pack_exhausted"
        {
            logHTTPError(endpoint: endpointPath, status: 409, code: coded.detail.code)
            throw NetworkError.packExhausted
        }

        // #236: a family topic with no question in this language (it thinned
        // out after the topics list was cached). The app hides the topic.
        if httpResponse.statusCode == 409,
           let coded = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data),
           coded.detail.code == "family_topic_empty"
        {
            logHTTPError(endpoint: endpointPath, status: 409, code: coded.detail.code)
            throw NetworkError.familyTopicEmpty
        }

        // #242: a rotating extra category that is gone (400) or has nothing
        // left this phone has not played (409). Neither is a failure.
        if [400, 409].contains(httpResponse.statusCode),
           let coded = try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data)
        {
            if coded.detail.code == "extra_category_invalid" {
                logHTTPError(endpoint: endpointPath, status: httpResponse.statusCode, code: coded.detail.code)
                throw NetworkError.extraCategoryInvalid
            }
            if coded.detail.code == "extra_category_exhausted" {
                logHTTPError(endpoint: endpointPath, status: httpResponse.statusCode, code: coded.detail.code)
                throw NetworkError.extraCategoryExhausted
            }
        }

        // #232: a shared quiz that cannot be created or started; the code
        // decides what the player is told. A 404 also means the switch is off.
        if endpointPath.hasPrefix("/api/v1/shared-quizzes"), [404, 409].contains(httpResponse.statusCode) {
            let code = (try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data))?.detail.code
            logHTTPError(endpoint: endpointPath, status: httpResponse.statusCode, code: code)
            throw NetworkError.sharedQuizUnavailable(SharedQuizUnavailable(statusCode: httpResponse.statusCode, code: code))
        }

        guard (200 ... 299).contains(httpResponse.statusCode) else {
            let statusCode = httpResponse.statusCode
            Logger.network.error("❌ HTTP error: \(statusCode, privacy: .public)")
            if let responseString = String(data: data, encoding: .utf8) {
                Logger.network.error("📄 Response body: \(responseString, privacy: .public)")
            }
            // Surface the backend's error detail (e.g. "question database is empty") instead of a generic message.
            let errorResponse = try? JSONDecoder().decode(ErrorResponse.self, from: data)
            logHTTPError(
                endpoint: endpointPath,
                status: statusCode,
                code: (try? JSONDecoder().decode(AnswerRetryWrapper.self, from: data))?.detail.code,
                detail: errorResponse?.detail
            )
            if let errorResponse {
                throw NetworkError.serverError(statusCode: statusCode, message: errorResponse.detail)
            }

            // Non-decodable body (edge-proxy error page, empty body): keep the
            // status code on the thrown error — callers hook on it (endSession's
            // 404 → sessionNotFound must hold for ANY 404, not only ones whose
            // body decodes as ErrorResponse).
            throw NetworkError.serverError(statusCode: statusCode, message: "HTTP \(statusCode)")
        }

        return data
    }

    /// Void variant for endpoints with no response body to decode.
    private func performRequest(_ request: URLRequest, endpointPath: String) async throws {
        _ = try await performRequestData(request, endpointPath: endpointPath)
    }

    // MARK: - Session Management

    func createSession(maxQuestions: Int = 10, difficulty: String = "medium", language: String = "en", categories: [String] = [], userId: String? = nil, includeImages: Bool = false, includeSounds: Bool = false, skipLocalQuestions: Bool = false, packId: String? = nil, ageBand: String? = nil) async throws -> QuizSession {
        let endpoint = baseURL.appendingPathComponent("/api/v1/sessions")

        let base = baseURL
        Logger.network.debug("🌐 Base URL: \(base, privacy: .public)")
        Logger.network.debug("🌐 Full endpoint: \(endpoint, privacy: .public)")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        // TestFlight/dev installs announce themselves so the backend may widen
        // the question pool to pending_review content. App Store builds send
        // nothing — absence of the header always means approved-only.
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }
        // #185 track G: the session remembers what this build understands —
        // coded "say it again" 400s and question audio that reads the option
        // labels this build displays.
        request.setValue(Self.clientCapabilities, forHTTPHeaderField: "X-Client-Capabilities")

        var body: [String: Any] = [
            "max_questions": maxQuestions,
            "difficulty": difficulty,
            "mode": "single",
            "language": language,
            "include_images": includeImages,
            // #267: sound questions, only when the app reads questions aloud.
            "include_sounds": includeSounds,
            // #206: only universal questions when the player switched local ones off.
            "skip_local_questions": skipLocalQuestions,
        ]

        // Add category filter if any selected (#82 item 4: multi-select list;
        // empty = all categories, omit the key entirely)
        if !categories.isEmpty {
            body["categories"] = categories
        }

        // Add user_id for usage tracking (freemium)
        if let userId = userId {
            body["user_id"] = userId
        }

        // Custom pack (#95): play a specific generated pack by id. The backend
        // sources questions from this pack and bypasses the free quota.
        if let packId {
            body["pack_id"] = packId
        }

        // #236: a family round; the server sets its size, difficulty and images.
        if let ageBand {
            body["age_band"] = ageBand
        }

        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let endpointPath = "/api/v1/sessions"
        Logger.network.debug("🌐 POST \(endpoint, privacy: .public)")

        let data = try await performRequestData(request, endpointPath: endpointPath)

        return try await MainActor.run {
            let decoder = JSONDecoder()
            decoder.dateDecodingStrategy = .iso8601
            return try decoder.decode(QuizSession.self, from: data)
        }
    }

    func familyTopics(language: String) async throws -> FamilyTopicsResponse {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/family/topics"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [URLQueryItem(name: "language", value: language)]
        guard let url = components.url else { throw NetworkError.invalidURL }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        // Same header contract as createSession: the server shows a topic only
        // when this build's channel has a whole round of it.
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }

        let data = try await performRequestData(request, endpointPath: "/api/v1/family/topics")
        return try JSONDecoder().decode(FamilyTopicsResponse.self, from: data)
    }

    func extraCategories(language: String) async throws -> ExtraCategoriesResponse {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/categories/extra"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [URLQueryItem(name: "language", value: language)]
        guard let url = components.url else { throw NetworkError.invalidURL }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        // Same header contract as createSession: a category is offered only
        // when this build's channel has its questions.
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }

        let data = try await performRequestData(request, endpointPath: "/api/v1/categories/extra")
        return try JSONDecoder().decode(ExtraCategoriesResponse.self, from: data)
    }

    func questionAvailability(requestedCount: Int, difficulty: String, language: String, categories: [String], includeImages: Bool, skipLocalQuestions: Bool, excludedQuestionIds: [String]) async throws -> QuestionAvailability {
        let endpoint = baseURL.appendingPathComponent("/api/v1/questions/availability")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        // Same header contract as createSession: a TestFlight install is served
        // pending_review questions, so its count must include them or the alert
        // would under-report the corpus this build actually plays from.
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }

        var body: [String: Any] = [
            "requested_count": requestedCount,
            "difficulty": difficulty,
            "language": language,
            "include_images": includeImages,
            "skip_local_questions": skipLocalQuestions,
            "excluded_question_ids": excludedQuestionIds,
        ]
        if !categories.isEmpty {
            body["categories"] = categories
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let endpointPath = "/api/v1/questions/availability"
        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) for \(requestedCount, privacy: .public) questions")

        let data = try await performRequestData(request, endpointPath: endpointPath)
        return try await MainActor.run {
            try JSONDecoder().decode(QuestionAvailability.self, from: data)
        }
    }

    func startQuiz(sessionId: String, excludedQuestionIds: [String] = []) async throws -> QuizResponse {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/start"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [URLQueryItem(name: "audio", value: "true")]

        guard let url = components.url else {
            throw NetworkError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        // Send excluded question IDs in request body
        let body: [String: Any] = [
            "excluded_question_ids": excludedQuestionIds,
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let endpointPath = "/api/v1/sessions/{id}/start"
        Logger.network.debug("🌐 POST \(url, privacy: .public) with \(excludedQuestionIds.count, privacy: .public) excluded IDs")

        let data = try await performRequestData(request, endpointPath: endpointPath)
        return try await decodeQuizResponse(from: data)
    }

    func endSession(sessionId: String) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "DELETE"

        Logger.network.debug("🌐 DELETE \(endpoint, privacy: .public)")

        // 404 → sessionNotFound is a caller-side hook: the generic surfaces
        // .serverError(404, …) for EVERY 404 (decoded backend detail or not),
        // and this remaps it — every other status/error passes through unchanged.
        do {
            try await performRequest(request, endpointPath: "/api/v1/sessions/{id}")
        } catch let NetworkError.serverError(statusCode, _) where statusCode == 404 {
            throw NetworkError.sessionNotFound
        }
    }

    // MARK: - Session Extend

    func extendSession(sessionId: String, minutes: Int = 30) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/extend")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(["minutes": minutes])

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (extend \(minutes, privacy: .public)min)")

        try await performRequest(request, endpointPath: "/api/v1/sessions/{id}/extend")
    }

    // MARK: - Generic TTS (#132 E recap narration)

    func synthesizeSpeech(text: String, language: String?) async throws -> Data {
        let endpoint = baseURL.appendingPathComponent("/api/v1/tts/synthesize")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        var body = ["text": text]
        body["language"] = language
        request.httpBody = try JSONEncoder().encode(body)

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (tts, \(text.count, privacy: .public) chars)")

        return try await performRequestData(request, endpointPath: "/api/v1/tts/synthesize")
    }

    // MARK: - Question Rating

    func rateQuestion(sessionId: String, rating: Int) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/rate")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(["rating": rating])

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (rating: \(rating, privacy: .public))")

        try await performRequest(request, endpointPath: "/api/v1/sessions/{id}/rate")
    }

    func flagQuestion(sessionId: String, reason: String?) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/flag")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        var body: [String: String] = [:]
        if let reason { body["reason"] = reason }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (flag)")

        try await performRequest(request, endpointPath: "/api/v1/sessions/{id}/flag")
    }

    // MARK: - Voice Submission

    func submitVoiceAnswer(sessionId: String, audioData: Data, fileName: String = "answer.m4a", questionId: String? = nil, rejectedTranscripts: [String] = [], readBack: Bool = false) async throws -> QuizResponse {
        // #133 1a: the route takes `question_id` as a QUERY param (the body is the
        // multipart audio), and rejects a mismatch BEFORE paying for transcription.
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/voice/submit/\(sessionId)"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        var queryItems: [URLQueryItem] = []
        if let questionId {
            queryItems.append(URLQueryItem(name: "question_id", value: questionId))
        }
        // #208.3: a backend without the parameter ignores it (and so does an
        // old one, which then simply sends no `read_back`).
        if readBack {
            queryItems.append(URLQueryItem(name: "read_back", value: "true"))
        }
        if !queryItems.isEmpty {
            components.queryItems = queryItems
        }

        guard let endpoint = components.url else {
            throw NetworkError.invalidURL
        }

        let boundary = UUID().uuidString
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        // Voice submission requires longer timeout due to:
        // 1. Audio upload, 2. Whisper transcription, 3. GPT-4 evaluation, 4. TTS generation
        request.timeoutInterval = 120 // 2 minutes for AI processing

        // Build multipart form data
        var body = Data()
        body.append(Data("--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"audio\"; filename=\"\(fileName)\"\r\n".utf8))
        body.append(Data("Content-Type: audio/m4a\r\n\r\n".utf8))
        body.append(audioData)
        // #204.2: a backend without the field ignores the extra form part.
        if let rejected = RejectedTranscripts.formValue(rejectedTranscripts) {
            body.append(Data("\r\n--\(boundary)\r\n".utf8))
            body.append(Data("Content-Disposition: form-data; name=\"rejected_transcripts\"\r\n\r\n".utf8))
            body.append(Data(rejected.utf8))
        }
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))

        request.httpBody = body

        let endpointPath = "/api/v1/voice/submit/{id}"
        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (audio: \(audioData.count, privacy: .public) bytes)")

        let data = try await performRequestData(request, endpointPath: endpointPath)
        return try await decodeQuizResponse(from: data)
    }

    func submitTextInput(sessionId: String, input: String, audio: Bool = true, questionId: String? = nil) async throws -> QuizResponse {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/input"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [URLQueryItem(name: "audio", value: audio ? "true" : "false")]

        guard let url = components.url else {
            throw NetworkError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        // Text submission with GPT-4 evaluation and TTS
        request.timeoutInterval = 60

        // Build JSON body. #133 1a: `question_id` scopes the submit to the question
        // it answers (SubmitInputRequest.question_id) — omitted when nil so the
        // legacy un-scoped behaviour stays reachable.
        var body = ["input": input]
        if let questionId {
            body["question_id"] = questionId
        }
        request.httpBody = try JSONEncoder().encode(body)

        let endpointPath = "/api/v1/sessions/{id}/input"
        Logger.network.debug("🌐 POST \(url, privacy: .public) (text: \(input.prefix(50), privacy: .public)...)")
        // Breadcrumb: metadata only — do NOT include the text input (may be user answer).

        let data = try await performRequestData(request, endpointPath: endpointPath)
        return try await decodeQuizResponse(from: data)
    }

    /// #182 long-poll for the next question of a still-generating pack. Empty
    /// body, same auth as `/input`. The timeout must outlast the server's ~8 s
    /// wait, or the client would cancel every hold and hammer the endpoint.
    func nextQuestion(sessionId: String, audio: Bool = true) async throws -> QuizResponse {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/sessions/\(sessionId)/next-question"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [URLQueryItem(name: "audio", value: audio ? "true" : "false")]

        guard let url = components.url else {
            throw NetworkError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 30

        let endpointPath = "/api/v1/sessions/{id}/next-question"
        Logger.network.debug("🌐 POST \(url, privacy: .public)")

        let data = try await performRequestData(request, endpointPath: endpointPath)
        return try await decodeQuizResponse(from: data)
    }

    // MARK: - Feedback (#109)

    func submitFeedback(message: String, metadataJSON: String?, appVersion: String?, screenshotPNG: Data?, audioWAV: Data?, logsText: String?) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/feedback")

        let boundary = UUID().uuidString
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 60

        // Multipart builder — same shape as submitVoiceAnswer, extended with
        // plain form fields and multiple file parts.
        var body = Data()
        func appendField(_ name: String, _ value: String) {
            body.append(Data("--\(boundary)\r\n".utf8))
            body.append(Data("Content-Disposition: form-data; name=\"\(name)\"\r\n\r\n".utf8))
            body.append(Data(value.utf8))
            body.append(Data("\r\n".utf8))
        }
        func appendFile(_ name: String, filename: String, contentType: String, data: Data) {
            body.append(Data("--\(boundary)\r\n".utf8))
            body.append(Data("Content-Disposition: form-data; name=\"\(name)\"; filename=\"\(filename)\"\r\n".utf8))
            body.append(Data("Content-Type: \(contentType)\r\n\r\n".utf8))
            body.append(data)
            body.append(Data("\r\n".utf8))
        }

        appendField("message", message)
        if let metadataJSON { appendField("metadata", metadataJSON) }
        if let appVersion { appendField("app_version", appVersion) }
        if let screenshotPNG { appendFile("screenshot", filename: "screenshot.png", contentType: "image/png", data: screenshotPNG) }
        if let audioWAV, !audioWAV.isEmpty {
            appendFile("audio", filename: "feedback.wav", contentType: "audio/wav", data: audioWAV)
        }
        if let logsText, !logsText.isEmpty {
            appendFile("logs", filename: "hangs-logs.txt", contentType: "text/plain", data: Data(logsText.utf8))
        }
        body.append(Data("--\(boundary)--\r\n".utf8))
        request.httpBody = body

        let endpointPath = "/api/v1/feedback"
        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (feedback: \(body.count, privacy: .public) bytes)")
        breadcrumbRequest(method: "POST", endpoint: endpointPath)

        let (data, response) = try await sendAuthorized(request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw NetworkError.invalidResponse
        }
        breadcrumbResponse(endpoint: endpointPath, status: httpResponse.statusCode, bytes: data.count)

        guard (200 ... 299).contains(httpResponse.statusCode) else {
            logHTTPError(endpoint: endpointPath, status: httpResponse.statusCode)
            if let errorResponse = try? JSONDecoder().decode(ErrorResponse.self, from: data) {
                throw NetworkError.serverError(statusCode: httpResponse.statusCode, message: errorResponse.detail)
            }
            throw NetworkError.invalidResponse
        }
    }

    // MARK: - Voice samples (#197)

    /// One saved answer recording + its sidecar to `POST /voice-samples`.
    /// Only called while the switch is on, which is the tester's consent (the
    /// one-time question or the Settings switch), so every upload declares it.
    /// The server takes allowlisted accounts, or consenting testers once its
    /// consented mode is on; a 403 or another permanent 4xx makes the uploader
    /// drop that recording.
    func uploadVoiceSample(stamp: String, wav: Data, sidecarJSON: Data) async throws {
        try await uploadVoiceSample(stamp: stamp, wav: wav, sidecarJSON: sidecarJSON, kind: nil)
    }

    /// `kind` (#263.8): `readout` for a read-out clip; `nil` sends no field,
    /// which the server takes as an answer, exactly as before.
    func uploadVoiceSample(stamp: String, wav: Data, sidecarJSON: Data, kind: String?) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/voice-samples")
        let boundary = UUID().uuidString
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 60

        var body = Data()
        func appendField(_ name: String, _ value: Data) {
            body.append(Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n".utf8))
            body.append(value)
            body.append(Data("\r\n".utf8))
        }
        appendField("consent", Data("true".utf8))
        appendField("stamp", Data(stamp.utf8))
        appendField("sidecar", sidecarJSON)
        if let kind { appendField("kind", Data(kind.utf8)) }
        body.append(Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"\(stamp).wav\"\r\n".utf8))
        body.append(Data("Content-Type: audio/wav\r\n\r\n".utf8))
        body.append(wav)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        request.httpBody = body

        let endpointPath = "/api/v1/voice-samples"
        breadcrumbRequest(method: "POST", endpoint: endpointPath)
        let (data, response) = try await sendAuthorized(request)
        guard let httpResponse = response as? HTTPURLResponse else {
            throw NetworkError.invalidResponse
        }
        breadcrumbResponse(endpoint: endpointPath, status: httpResponse.statusCode, bytes: data.count)
        guard (200 ... 299).contains(httpResponse.statusCode) else {
            throw NetworkError.serverError(statusCode: httpResponse.statusCode, message: "voice sample upload failed")
        }
    }

    // MARK: - Audio Download

    func downloadAudio(from urlString: String) async throws -> Data {
        // Handle relative vs absolute URLs
        let url: URL
        if urlString.hasPrefix("http") {
            guard let absoluteURL = URL(string: urlString) else {
                throw NetworkError.invalidURL
            }
            url = absoluteURL
        } else {
            url = baseURL.appendingPathComponent(urlString)
        }

        Logger.network.debug("🌐 GET \(url, privacy: .public)")

        // IMPORTANT: Disable caching for audio downloads
        // Backend returns same URL for different questions, so we must bypass cache
        var request = URLRequest(url: url)
        request.cachePolicy = .reloadIgnoringLocalCacheData
        request.timeoutInterval = 10 // Audio downloads should not block the quiz flow

        // Audio routes are auth-gated (require_auth_or_grace) — the request must
        // carry the bearer like every other endpoint, incl. the single-flight
        // 401-refresh-retry. Task cancellation propagates natively through
        // `session.data(for:)` (throws URLError(.cancelled)).
        let (data, response) = try await sendAuthorized(request)

        guard let httpResponse = response as? HTTPURLResponse,
              (200 ... 299).contains(httpResponse.statusCode)
        else {
            if let status = (response as? HTTPURLResponse)?.statusCode {
                logHTTPError(endpoint: "audio-download", status: status)
            }
            throw NetworkError.invalidResponse
        }

        // Verify download integrity by checking Content-Length
        if let expectedLength = httpResponse.value(forHTTPHeaderField: "Content-Length"),
           let expectedBytes = Int64(expectedLength),
           expectedBytes > 0
        {
            let actualBytes = Int64(data.count)

            if actualBytes != expectedBytes {
                Logger.network.warning("⚠️ Download size mismatch: expected \(expectedBytes, privacy: .public) bytes, got \(actualBytes, privacy: .public) bytes")
                throw NetworkError.invalidResponse
            }

            Logger.network.debug("✓ Download integrity verified: \(actualBytes, privacy: .public) bytes")
        }

        return data
    }

    // MARK: - Dictation (#208.8)

    func transcribeDictation(audioWAV: Data, language: String) async throws -> String {
        let endpoint = baseURL.appendingPathComponent("/api/v1/voice/dictation")

        let boundary = UUID().uuidString
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        // Upload of up to 2 min of audio plus one transcription.
        request.timeoutInterval = 60

        var body = Data()
        body.append(Data("--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"language\"\r\n\r\n".utf8))
        body.append(Data(language.utf8))
        body.append(Data("\r\n--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"audio\"; filename=\"dictation.wav\"\r\n".utf8))
        body.append(Data("Content-Type: audio/wav\r\n\r\n".utf8))
        body.append(audioWAV)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        request.httpBody = body

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public) (dictation: \(audioWAV.count, privacy: .public) bytes)")

        let data = try await performRequestData(request, endpointPath: "/api/v1/voice/dictation")

        struct DictationResponse: Decodable {
            let text: String
        }
        return try JSONDecoder().decode(DictationResponse.self, from: data).text
    }

    // MARK: - Usage / Freemium

    func getUsage() async throws -> UsageInfo {
        let endpoint = baseURL.appendingPathComponent("/api/v1/usage/me")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "GET"
        request.timeoutInterval = 10

        Logger.network.debug("🌐 GET \(endpoint, privacy: .public)")

        let data = try await performRequestData(request, endpointPath: "/api/v1/usage/me")

        let decoder = JSONDecoder()
        return try decoder.decode(UsageInfo.self, from: data)
    }

    func syncEntitlements() async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/entitlements/sync")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 15

        Logger.network.debug("🌐 POST \(endpoint, privacy: .public)")

        try await performRequest(request, endpointPath: "/api/v1/entitlements/sync")
    }

    // MARK: - Analytics (#51)

    func postAnalyticsEvents(_ batch: AnalyticsBatch) async throws {
        let endpoint = baseURL.appendingPathComponent("/api/v1/analytics/events")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10
        request.httpBody = try batch.encoded()

        try await performRequest(request, endpointPath: "/api/v1/analytics/events")
    }

    // MARK: - Daily challenge (#205)

    func fetchDailyChallenge(date: String, language: String) async throws -> DailyChallengeState {
        guard var components = URLComponents(url: baseURL.appendingPathComponent("/api/v1/daily-challenge"), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        components.queryItems = [
            URLQueryItem(name: "date", value: date),
            URLQueryItem(name: "language", value: language),
        ]
        guard let url = components.url else { throw NetworkError.invalidURL }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 10

        let data = try await performRequestData(request, endpointPath: "/api/v1/daily-challenge")
        return try JSONDecoder().decode(DailyChallengeState.self, from: data)
    }

    func startDailyChallenge(date: String, language: String) async throws -> DailyStartResult {
        let endpoint = baseURL.appendingPathComponent("/api/v1/daily-challenge/start")

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        // Same headers as createSession: the server builds an ordinary quiz
        // session from this request.
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }
        request.setValue(Self.clientCapabilities, forHTTPHeaderField: "X-Client-Capabilities")
        request.httpBody = try Self.dailyStartBody(date: date, language: language)

        let data = try await performRequestData(request, endpointPath: "/api/v1/daily-challenge/start")
        return try await MainActor.run {
            let decoder = JSONDecoder()
            decoder.dateDecodingStrategy = .iso8601
            return try decoder.decode(DailyStartResult.self, from: data)
        }
    }

    /// #205.8: the device's offset from UTC rides along, so the server knows
    /// where the player's day ends (the extra questions expire then).
    nonisolated static func dailyStartBody(date: String, language: String, timeZone: TimeZone = .current) throws -> Data {
        try JSONSerialization.data(withJSONObject: [
            "date": date,
            "language": language,
            "utc_offset_minutes": timeZone.secondsFromGMT() / 60,
        ] as [String: Any])
    }

    // MARK: - Helper Methods

    private func decodeQuizResponse(from data: Data) async throws -> QuizResponse {
        return try await MainActor.run {
            let decoder = JSONDecoder()
            decoder.dateDecodingStrategy = .iso8601
            // Note: Using manual CodingKeys in models, not automatic snake_case conversion

            do {
                return try decoder.decode(QuizResponse.self, from: data)
            } catch {
                Logger.network.error("❌ Decoding error: \(error, privacy: .public)")
                if let jsonString = String(data: data, encoding: .utf8) {
                    Logger.network.error("📄 Response JSON: \(jsonString, privacy: .public)")
                }
                // Log detailed decoding error
                if let decodingError = error as? DecodingError {
                    switch decodingError {
                    case let .keyNotFound(key, context):
                        Logger.network.error("🔍 Missing key: \(key.stringValue, privacy: .public) at path: \(context.codingPath.map { $0.stringValue }.joined(separator: " -> "), privacy: .public)")
                    case let .typeMismatch(type, context):
                        Logger.network.error("🔍 Type mismatch for \(String(describing: type), privacy: .public) at path: \(context.codingPath.map { $0.stringValue }.joined(separator: " -> "), privacy: .public)")
                        Logger.network.error("   Expected: \(String(describing: type), privacy: .public), context: \(context.debugDescription, privacy: .public)")
                    case let .valueNotFound(type, context):
                        Logger.network.error("🔍 Value not found for \(String(describing: type), privacy: .public) at path: \(context.codingPath.map { $0.stringValue }.joined(separator: " -> "), privacy: .public)")
                    case let .dataCorrupted(context):
                        Logger.network.error("🔍 Data corrupted at path: \(context.codingPath.map { $0.stringValue }.joined(separator: " -> "), privacy: .public)")
                        Logger.network.error("   Debug: \(context.debugDescription, privacy: .public)")
                    @unknown default:
                        Logger.network.error("🔍 Unknown decoding error")
                    }
                }
                throw NetworkError.decodingError(error)
            }
        }
    }
}

// MARK: - Error Types

/// Backend error response structure
private nonisolated struct ErrorResponse: Decodable, Sendable {
    let detail: String
}

/// Why the server asked for the answer again (#185 track G, `answer-codes`):
/// nothing was graded, scored or charged.
nonisolated enum AnswerRetryCode: String, Sendable {
    /// Nothing usable was heard.
    case noSpeech = "no_speech"
    /// Speech, but no answer in it.
    case noAnswer = "no_answer"
    /// An MCQ answer that names no single option.
    case mcqUnmatched = "mcq_unmatched"
}

/// `{"detail": {"code": "mcq_unmatched", "message": "…", "heard": "…"}}`.
private nonisolated struct AnswerRetryWrapper: Decodable, Sendable {
    struct Detail: Decodable, Sendable {
        let code: String
        let heard: String?
    }

    let detail: Detail
}

/// Backend 429 response wraps QuotaLimitError in "detail" field
private nonisolated struct QuotaLimitErrorWrapper: Decodable, Sendable {
    let detail: QuotaLimitError
}

/// The voice-allowance 429 (`VoiceLimitError`), wrapped the same way.
private nonisolated struct VoiceLimitErrorWrapper: Decodable, Sendable {
    let detail: VoiceLimitError
}

/// Backend 409 for a submit whose `question_id` the session cannot grade (#133 1a):
/// `{"detail": {"code": "question_mismatch", "current_question_id": "…"}}`.
/// `current_question_id` is nullable server-side (a session with no open question).
private nonisolated struct QuestionMismatchWrapper: Decodable, Sendable {
    struct Detail: Decodable, Sendable {
        let code: String
        let currentQuestionId: String?

        enum CodingKeys: String, CodingKey {
            case code
            case currentQuestionId = "current_question_id"
        }
    }

    let detail: Detail
}

enum NetworkError: LocalizedError {
    case invalidResponse
    case invalidURL
    case decodingError(Error)
    case serverError(statusCode: Int, message: String)
    case quotaLimitReached(QuotaLimitError)
    /// HTTP 429 `voice_limit_reached` (2026-11-21): this month's free voice
    /// answers are used up. Nothing was transcribed or charged; the question
    /// is still open for a typed or tapped answer.
    case voiceLimitReached(VoiceLimitError)
    case sessionNotFound
    /// HTTP 409 `question_mismatch` (#133 1a): the submitted `question_id` is
    /// neither the session's current question nor the last one it graded, so the
    /// server refused to grade it and mutated nothing. Carries the server's
    /// current question id (nullable) for diagnostics. Never retryable — the
    /// request demonstrably reached application code.
    case questionMismatch(currentQuestionId: String?)
    /// A coded "say it again" 400 from a submit route (#185 track G). `heard`
    /// is the transcript an `mcq_unmatched` could not place.
    case answerNotCaptured(code: AnswerRetryCode, heard: String?)
    /// HTTP 400 `session_finished` (#189): the set already ended server-side
    /// (its last answer was graded before the driver confirmed it), so there
    /// is nothing left to answer or skip. Not a failure — end into the results.
    case sessionFinished
    /// HTTP 409 `pack_exhausted` (#200): every question of the pack is in the
    /// start's exclusions. Not a failure — the pack can start over.
    case packExhausted
    /// HTTP 404/409 from a shared-quiz route (#232).
    case sharedQuizUnavailable(SharedQuizUnavailable)
    /// HTTP 409 `family_topic_empty` (#236): the family topic has no question
    /// in this language. Not a failure — Home hides the topic.
    case familyTopicEmpty
    /// HTTP 400 `extra_category_invalid` (#242): the extra category is no
    /// longer on offer. Not a failure — Home falls back to all categories.
    case extraCategoryInvalid
    /// HTTP 409 `extra_category_exhausted` (#242): this phone has played every
    /// question of the extra category. Not a failure — a calm message, never
    /// the reset-history offer.
    case extraCategoryExhausted
    /// #255: too many question reports from this account, in the last minute
    /// or today (`report_limit_minute` / `report_limit_daily`).
    case reportLimit(daily: Bool)

    var isExtraCategoryAnswer: Bool {
        switch self {
        case .extraCategoryInvalid, .extraCategoryExhausted: true
        default: false
        }
    }

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return String(localized: "Invalid server response", bundle: .interface, locale: .interface, comment: "Network error: server returned a malformed response")
        case .invalidURL:
            return String(localized: "Invalid URL", bundle: .interface, locale: .interface, comment: "Network error: the request URL could not be built")
        case let .decodingError(error):
            return String(localized: "Failed to decode response: \(error.localizedDescription)", bundle: .interface, locale: .interface, comment: "Network error: response body could not be decoded; placeholder is the underlying error")
        case let .serverError(_, message):
            // Server-provided message, already localized by the backend — do not wrap.
            return message
        case .quotaLimitReached:
            return String(localized: "Free question limit reached", bundle: .interface, locale: .interface, comment: "Network error: user hit the free monthly question quota")
        case .voiceLimitReached:
            return String(localized: "This month's free voice answers are used up. Keep playing by typing or tapping.", bundle: .interface, locale: .interface, comment: "Question screen notice, shown once a month: the free voice answers are used up and the quiz goes on with typed and tapped answers")
        case .sessionNotFound:
            return String(localized: "Session not found or already ended", bundle: .interface, locale: .interface, comment: "Network error: the quiz session is no longer active")
        case .questionMismatch:
            return String(localized: "The quiz moved on to another question", bundle: .interface, locale: .interface, comment: "Network error: the answer was submitted for a question the session is no longer on")
        case .answerNotCaptured:
            return String(localized: "I didn't catch your answer, please try again.", bundle: .interface, locale: .interface, comment: "Question screen: shown above the mic during the one automatic re-record after an empty answer; the same line is spoken")
        case .sessionFinished:
            return String(localized: "Session not found or already ended", bundle: .interface, locale: .interface, comment: "Network error: the quiz session is no longer active")
        case .packExhausted:
            return String(localized: "You've played every question in this pack.", bundle: .interface, locale: .interface, comment: "A custom pack has nothing left this phone has not played")
        case let .sharedQuizUnavailable(reason):
            return reason.message
        case .familyTopicEmpty:
            return String(localized: "This topic has no questions in your quiz language yet.", bundle: .interface, locale: .interface, comment: "#236 family mode: the chosen topic has no question in the quiz language")
        case .extraCategoryInvalid:
            return ExtraCategoryNotice.invalid
        case .extraCategoryExhausted:
            return ExtraCategoryNotice.exhausted
        case let .reportLimit(daily):
            return daily ? QuestionReportNotice.limitDaily.message : QuestionReportNotice.limitMinute.message
        }
    }
}
