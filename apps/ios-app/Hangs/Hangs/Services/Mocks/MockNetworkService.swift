//
//  MockNetworkService.swift
//  Hangs
//
//  Mock NetworkService for DEBUG builds (SwiftUI previews, UI-test mode).
//

import Clocks
@preconcurrency import Foundation
import os

#if DEBUG
    @MainActor
    final class MockNetworkService: NetworkServiceProtocol {
        /// #212: a game together starts with the host's session start.
        var onStartQuiz: (() -> Void)?
        var mockSession: QuizSession?
        var mockResponse: QuizResponse?
        /// Optional override for `submitTextInput` so UI tests can return a
        /// response that includes an `Evaluation` without overwriting the
        /// start-quiz fixture used by `startQuiz`. Falls back to `mockResponse`.
        var mockTextInputResponse: QuizResponse?
        /// Backend-like session totals (#188 G14, see +Scoring): each text
        /// answer adds its verdict's points to the session instead of
        /// returning the fixture's frozen totals. Off for unit tests that pin
        /// a fixed response; the UI-test app turns it on.
        var tracksSessionScore = false
        var trackedScore: Double = 0
        var trackedAnswered = 0
        var trackedCorrect = 0
        var mockAudioData: Data?
        var shouldFail = false
        /// When set, `getUsage` returns this instead of the default fixture — lets
        /// tests pin the quota state (e.g. the ≤5-remaining completion upsell, #94).
        var stubbedUsage: UsageInfo?
        /// Successive `getUsage` responses, consumed in call order (falls back to
        /// `stubbedUsage`/the default fixture once exhausted) — lets a test pin a
        /// PRE-sync mirror against a POST-sync one without racing a `stubbedUsage`
        /// swap against the fetch it is meant to affect (#133 audit 1d).
        var stubbedUsageSequence: [UsageInfo] = []
        /// Number of times `getUsage` was invoked — asserts the post-restore
        /// reconciliation bridge (#102 finding 3) actually refreshes usage, not
        /// just entitlements.
        var getUsageCallCount = 0
        /// #132 E: chunks handed to `synthesizeSpeech`, in call order.
        var synthesizedTexts: [String] = []
        /// When set, `getUsage` throws this error instead of returning — lets a
        /// test exercise the #FIX2 bounded-retry / failed-load path without
        /// tripping `shouldFail` for every other call.
        var getUsageError: Error?
        /// When > 0, `getUsage` throws this many times before succeeding,
        /// decrementing on each call — lets a test assert the #FIX2 bounded
        /// retry recovers (fails N times, then loads).
        var getUsageFailuresBeforeSuccess = 0
        /// #235.1 (see +Conditions): awaited by every call once it is recorded,
        /// before it answers — lets a test hold ANY call in flight with no
        /// wall-clock race (`hold(_:)`, or a closure of its own).
        var gates: [MockNetworkCall: @Sendable () async throws -> Void] = [:]
        /// #235.1: the bad network each call runs on (none = instant and correct).
        var networkConditions: [MockNetworkCall: NetworkCondition] = [:]
        /// What a condition's delays sleep on: a `TestClock` in logic tests.
        var networkClock: AnyClock<Duration> = .continuous
        /// #255: every question report that reached the "server", in order.
        var reportQuestionCalls: [PendingQuestionReport] = []
        /// #255: what the next report calls throw, consumed in order; once
        /// empty a report is stored and answered with its id.
        var reportQuestionErrors: [Error] = []
        /// #255 step 255.5: every accept-answer call, in order.
        var acceptAnswerCalls: [(sessionId: String, questionId: String)] = []
        /// What the next accept-answer calls throw, consumed in order.
        var acceptAnswerErrors: [Error] = []
        /// The answer once nothing is queued.
        var acceptAnswerResult = AcceptAnswerResult(result: .correct, selfAccepted: true, score: 1, answeredCount: 1)

        // Capture properties for unit-test assertions (additive — no behaviour change)
        var capturedTextInputAudio: Bool?
        var capturedTextInputInput: String?
        /// #133 1a: the `question_id` each submit path scoped itself to. The
        /// money invariant is that this is the question the player was looking
        /// at — a submit carrying the NEXT question's id double-charges quota and
        /// grades an unseen question.
        var capturedTextInputQuestionId: String?
        /// #184: the container the batch path uploaded (`answer.wav`) and its size.
        var capturedVoiceAnswerFileName: String?
        var capturedVoiceAnswerBytes = 0
        var capturedVoiceAnswerQuestionId: String?
        /// #204.2: the rejected transcripts each voice upload carried, in order.
        var capturedVoiceAnswerRejectedTranscripts: [[String]] = []
        /// #208.3: whether each voice upload asked for the read-back, in order.
        var capturedVoiceAnswerReadBack: [Bool] = []
        /// #208.8 UI-test seam: what the "server" heard in the NEXT voice
        /// upload. Set by `UITestSupport` when a scenario injects a spoken
        /// answer; the upload is then graded like a text answer and comes back
        /// with this transcript as `evaluation.userAnswer`. Consumed once.
        var nextVoiceTranscript: String?
        /// #208.8 dictation: every uploaded clip and its language, in order, and
        /// what the "server" hears (or the error it throws).
        var capturedDictationUploads: [(bytes: Int, language: String)] = []
        var dictationTranscript = "mock dictation"
        var dictationError: Error?
        /// When set, `submitTextInput` throws this instead of returning — the
        /// sibling of `submitVoiceAnswerError`, so a test can inject a permanent
        /// failure (e.g. the #133 409 `question_mismatch`) on the text path
        /// without tripping `shouldFail` for every other call.
        var submitTextInputError: Error?
        /// When set, `submitTextInput` sleeps this long first (cancellation
        /// propagates like URLSession's) — lets #178 assert the MCQ submit bound.
        var submitTextInputDelay: Duration?
        /// Number of times `submitTextInput` was invoked — the #79 typed↔voice race
        /// tests assert exactly ONE submission survives an interleaving.
        var submitTextInputCallCount = 0
        var capturedStartQuizExcludedIds: [String]?
        /// When set, `startQuiz` throws this — #200 drives the server's
        /// "nothing left of this pack" answer through it.
        var startQuizError: Error?
        /// When set, `createSession` throws this error instead of the default behaviour.
        var createSessionError: Error?
        /// #180 track C: mirrors the server's `not session.pack_id` guard — a
        /// paid pack is never gated by the free quota, so with this on the
        /// `createSessionError` (the quota 429) fires for free sessions only
        /// and a `packId` start goes through.
        var createSessionErrorSparesPackSessions = false
        /// The `packId` of the most recent `createSession` call (nil = free quiz).
        var capturedPackId: String?
        /// #117: what a pack's quiz opens with, so a UI test can tell it from
        /// an ordinary one. Nil: `mockResponse`, as for every quiz.
        var mockPackResponse: QuizResponse?
        /// When > 0, `createSession` throws a transient cold-start error
        /// (`URLError.timedOut`) this many times before succeeding, decrementing
        /// on each call — lets a test assert the FIX3 bounded transient-retry
        /// recovers a cold-start failure (fails N times, then creates the
        /// session). Independent of `createSessionError` (which is permanent).
        var createSessionFailuresBeforeSuccess = 0
        /// Number of times `createSession` was invoked — the #110 double-tap
        /// single-flight test asserts exactly ONE session is created from a
        /// concurrent Try-Again/Play-Again double-tap.
        var createSessionCallCount = 0
        /// Called at `createSession` entry — lets the #110 Try-Again test observe
        /// `quizState` DURING session creation. The pre-fix bug left the state
        /// `.error` while the flow ran on, and the end state alone cannot
        /// distinguish that (error → askingQuestion was already legal).
        var onCreateSession: (() -> Void)?
        /// When set, `endSession` throws this error instead of the default behaviour.
        /// Lets one test exercise the 404-only end-quiz path (#59.4) without making
        /// every other network call fail via `shouldFail`.
        var endSessionError: Error?
        /// When set, `submitVoiceAnswer` throws this error instead of the default behaviour.
        var submitVoiceAnswerError: Error?
        /// #131 Track A: when > 0, the SUBMIT calls throw the backend's retryable
        /// 503 this many times before succeeding — the staging cold-wake shape the
        /// founder hit on 2026-07-29. Lets a test assert the bounded retry recovers
        /// instead of surfacing OOPS. Siblings of `createSessionFailuresBeforeSuccess`.
        var textInputFailuresBeforeSuccess = 0
        var submitVoiceAnswerFailuresBeforeSuccess = 0
        var submitVoiceAnswerCallCount = 0
        /// The transient failure those two counters throw.
        static let coldWakeError = NetworkError.serverError(statusCode: 503, message: "machine waking")
        /// Number of times `endSession` was invoked — for assertions that X actually
        /// attempted server-side cleanup.
        var endSessionCallCount = 0

        /// Last `includeImages` value passed to `createSession` — asserts the Home
        /// toggle actually reaches the session request (#68).
        var capturedIncludeImages: Bool?
        /// #267: last `includeSounds` value passed to `createSession`.
        var capturedIncludeSounds: Bool?
        /// Last `skipLocalQuestions` sent with `createSession` / the availability
        /// probe — asserts the Categories switch reaches both requests (#206).
        var capturedSkipLocalQuestions: Bool?
        var capturedAvailabilitySkipLocalQuestions: Bool?

        /// Last `categories` value passed to `createSession` — asserts the Home
        /// multi-select actually reaches the session request (#82 item 4).
        var capturedCategories: [String]?
        /// #174: the length the session was actually created with. "Start with N
        /// questions" is only honest if this is N — the progress label reads it.
        var capturedMaxQuestions: Int?

        /// Number of times `syncEntitlements` was invoked — asserts the post-purchase
        /// bridge (issue #93) actually fires before the usage refresh.
        var syncEntitlementsCallCount = 0
        /// When set, `syncEntitlements` throws this error instead of succeeding.
        var syncEntitlementsError: Error?
        /// When > 0, `syncEntitlements` throws (`syncEntitlementsError` or a
        /// generic error) this many times before succeeding, decrementing on each
        /// call — lets tests assert the #102 bounded-retry-with-backoff behavior
        /// (fails N times, then recovers).
        var syncEntitlementsFailuresBeforeSuccess = 0

        // MARK: #232 shared quiz (see +SharedQuiz)

        /// What `createSharedQuiz` returns; nil = it throws `notFound`.
        var stubbedShareCreated: SharedQuizCreated?
        var createSharedQuizCalls: [(sessionId: String?, packId: String?, displayName: String?)] = []
        /// What `startSharedQuiz` returns; nil = a session from `mockSession`.
        var stubbedShareStart: SharedQuizStart?
        var startSharedQuizError: Error?
        var startSharedQuizCalls: [(token: String, displayName: String?)] = []
        /// What `sharedQuizResults` returns; nil = it throws `notFound`.
        var stubbedShareResults: SharedQuizResults?
        var sharedQuizResultsCallCount = 0

        // MARK: #205 daily challenge (see +Daily)

        /// What `fetchDailyChallenge` returns; nil = today not played yet.
        var stubbedDailyState: DailyChallengeState?
        /// When set, `fetchDailyChallenge` throws this.
        var fetchDailyChallengeError: Error?
        var fetchDailyChallengeCallCount = 0
        var capturedDailyFetchDate: String?
        var capturedDailyFetchLanguage: String?
        /// What `startDailyChallenge` returns; nil = a session from `mockSession`.
        var stubbedDailyStart: DailyStartResult?
        /// When set, `startDailyChallenge` throws this.
        var startDailyChallengeError: Error?
        var startDailyChallengeCallCount = 0
        var capturedDailyStartDate: String?
        var capturedDailyStartLanguage: String?
        /// UI-test mode: a scripted challenge the mock plays like the backend
        /// (five questions, crowd strips, the result once it is played).
        var dailyScript: DailyMockScript?

        // MARK: #239 daily crew (see +Daily)

        /// What `fetchDailyCrew` returns; nil = no crew yet (empty members).
        var stubbedDailyCrew: DailyCrew?
        /// When set, `fetchDailyCrew` throws this.
        var fetchDailyCrewError: Error?
        var fetchDailyCrewCallCount = 0
        /// When set, `removeDailyCrewMember` throws this.
        var removeDailyCrewMemberError: Error?
        var removedDailyCrewMemberIds: [String] = []

        func createSession(maxQuestions: Int, difficulty _: String, language _: String, categories: [String], userId _: String?, includeImages: Bool, includeSounds: Bool, skipLocalQuestions: Bool, packId: String?, ageBand: String?) async throws -> QuizSession {
            createSessionCallCount += 1
            capturedMaxQuestions = maxQuestions
            capturedPackId = packId
            capturedAgeBand = ageBand
            onCreateSession?()
            // Mirrors the real NetworkService's cancellation-cooperative behaviour
            // (Task cancellation propagates through `URLSession.data(for:)` as
            // `URLError.cancelled`) — lets a cancel-during-in-flight-start test
            // deterministically cancel from `onCreateSession` and observe the throw.
            try Task.checkCancellation()
            capturedIncludeImages = includeImages
            capturedIncludeSounds = includeSounds
            capturedSkipLocalQuestions = skipLocalQuestions
            capturedCategories = categories
            try await simulateNetwork(.createSession)
            if createSessionFailuresBeforeSuccess > 0 {
                createSessionFailuresBeforeSuccess -= 1
                throw URLError(.timedOut)
            }
            if let error = createSessionError, !(createSessionErrorSparesPackSessions && packId != nil) {
                throw error
            }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            if let ageBand, let familyScript { return familyScript.session(band: ageBand, size: maxQuestions) }
            guard let session = mockSession else {
                throw NetworkError.invalidResponse
            }
            return session
        }

        /// #236: the `age_band` of the most recent `createSession` (nil = not a family round).
        var capturedAgeBand: String?
        /// #236, UI-test mode: a scripted family round (see +Family).
        var familyScript: FamilyMockScript?
        /// #236: what `familyTopics` answers (the server with the switch off by default).
        var stubbedFamilyTopics = FamilyTopicsResponse(bands: [])
        var familyTopicsCallCount = 0
        var capturedFamilyTopicsLanguage: String?

        func familyTopics(language: String) async throws -> FamilyTopicsResponse {
            familyTopicsCallCount += 1
            capturedFamilyTopicsLanguage = language
            return stubbedFamilyTopics
        }

        /// #242: what `extraCategories` answers (the server with the switch off by default).
        var stubbedExtraCategories = ExtraCategoriesResponse(categories: [])
        var extraCategoriesCallCount = 0

        func extraCategories(language _: String) async throws -> ExtraCategoriesResponse {
            extraCategoriesCallCount += 1
            try await simulateNetwork(.extraCategories)
            return stubbedExtraCategories
        }

        /// #267: what `soundCredits` answers.
        var stubbedSoundCredits = SoundCreditsResponse(credits: MediaCredit.previewList)

        func soundCredits() async throws -> SoundCreditsResponse {
            try await simulateNetwork(.soundCredits)
            return stubbedSoundCredits
        }

        /// #174: when set, the pre-flight probe reports this instead of "plenty".
        /// `nil` means the corpus can serve whatever was requested, so the
        /// existing tests keep starting quizzes without touching the alert path.
        var stubbedAvailability: QuestionAvailability?
        /// When set, `questionAvailability` throws this — the probe must FAIL
        /// OPEN (a probe outage may never block a playable quiz).
        var questionAvailabilityError: Error?
        var questionAvailabilityCallCount = 0
        var capturedAvailabilityExcludedIds: [String]?
        var capturedAvailabilityRequestedCount: Int?

        func questionAvailability(requestedCount: Int, difficulty _: String, language _: String, categories _: [String], includeImages _: Bool, skipLocalQuestions: Bool, excludedQuestionIds: [String]) async throws -> QuestionAvailability {
            questionAvailabilityCallCount += 1
            capturedAvailabilitySkipLocalQuestions = skipLocalQuestions
            capturedAvailabilityRequestedCount = requestedCount
            capturedAvailabilityExcludedIds = excludedQuestionIds
            try await simulateNetwork(.questionAvailability)
            if let error = questionAvailabilityError { throw error }
            if let stubbed = stubbedAvailability { return stubbed }
            return QuestionAvailability(available: requestedCount, requested: requestedCount, sufficient: true)
        }

        func startQuiz(sessionId: String, excludedQuestionIds: [String] = []) async throws -> QuizResponse {
            capturedStartQuizExcludedIds = excludedQuestionIds
            onStartQuiz?()
            try await simulateNetwork(.startQuiz)
            (trackedScore, trackedAnswered, trackedCorrect) = (0, 0, 0)
            if let scripted = dailyScript?.startResponse(sessionId: sessionId) { return scripted }
            if let scripted = familyScript?.startResponse(sessionId: sessionId) { return scripted }
            if let error = startQuizError { throw error }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            guard let response = (capturedPackId == nil ? nil : mockPackResponse) ?? mockResponse else {
                throw NetworkError.invalidResponse
            }
            return response
        }

        func submitVoiceAnswer(sessionId: String, audioData: Data, fileName: String, questionId: String?, rejectedTranscripts: [String], readBack: Bool) async throws -> QuizResponse {
            submitVoiceAnswerCallCount += 1
            capturedVoiceAnswerRejectedTranscripts.append(rejectedTranscripts)
            capturedVoiceAnswerReadBack.append(readBack)
            capturedVoiceAnswerQuestionId = questionId
            capturedVoiceAnswerFileName = fileName
            capturedVoiceAnswerBytes = audioData.count
            try await simulateNetwork(.submitVoiceAnswer)
            if submitVoiceAnswerFailuresBeforeSuccess > 0 {
                submitVoiceAnswerFailuresBeforeSuccess -= 1
                throw Self.coldWakeError
            }
            if let error = submitVoiceAnswerError { throw error }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            if let transcript = nextVoiceTranscript {
                nextVoiceTranscript = nil
                return try await gradedVoiceResponse(
                    transcript: transcript, sessionId: sessionId, questionId: questionId
                )
            }
            guard let response = mockResponse else {
                throw NetworkError.invalidResponse
            }
            return response
        }

        /// The backend grades a voice upload exactly like the text of its
        /// transcript and echoes that transcript as `evaluation.userAnswer`.
        private func gradedVoiceResponse(transcript: String, sessionId: String, questionId: String?) async throws -> QuizResponse {
            let graded = try await submitTextInput(sessionId: sessionId, input: transcript, audio: false, questionId: questionId)
            guard let verdict = graded.evaluation else { return graded }
            return QuizResponse(
                success: graded.success,
                message: graded.message,
                session: graded.session,
                currentQuestion: graded.currentQuestion,
                evaluation: Evaluation(
                    userAnswer: transcript,
                    result: verdict.result,
                    points: verdict.points,
                    correctAnswer: verdict.correctAnswer,
                    questionId: verdict.questionId,
                    explanation: verdict.explanation,
                    headlineAnswer: verdict.headlineAnswer
                ),
                feedbackReceived: graded.feedbackReceived,
                audio: graded.audio,
                awaitingQuestion: graded.awaitingQuestion,
                crowd: graded.crowd
            )
        }

        // MARK: - Feedback (#109) capture + control

        /// When set, `submitFeedback` throws this instead of succeeding — lets a test
        /// exercise the send-failure path without tripping `shouldFail` for every call.
        var feedbackError: Error?
        var submitFeedbackCallCount = 0
        var capturedFeedbackMessage: String?
        var capturedFeedbackMetadataJSON: String?
        var capturedFeedbackAppVersion: String?
        var capturedFeedbackScreenshot: Data?
        var capturedFeedbackAudio: Data?
        var capturedFeedbackLogs: String?

        func submitFeedback(message: String, metadataJSON: String?, appVersion: String?, screenshotPNG: Data?, audioWAV: Data?, logsText: String?) async throws {
            submitFeedbackCallCount += 1
            capturedFeedbackMessage = message
            capturedFeedbackMetadataJSON = metadataJSON
            capturedFeedbackAppVersion = appVersion
            capturedFeedbackScreenshot = screenshotPNG
            capturedFeedbackAudio = audioWAV
            capturedFeedbackLogs = logsText
            try await simulateNetwork(.submitFeedback)
            if let feedbackError { throw feedbackError }
            if shouldFail { throw NetworkError.invalidResponse }
        }

        func submitTextInput(sessionId: String, input: String, audio: Bool, questionId: String?) async throws -> QuizResponse {
            submitTextInputCallCount += 1
            capturedTextInputAudio = audio
            capturedTextInputInput = input
            capturedTextInputQuestionId = questionId
            try await simulateNetwork(.submitTextInput)
            if let submitTextInputDelay {
                try await Task.sleep(for: submitTextInputDelay)
            }
            // Mirror URLSession semantics: a cancelled enclosing Task throws
            // URLError(.cancelled) — the 54.5 self-cancelling-auto-confirm vector.
            if Task.isCancelled {
                throw URLError(.cancelled)
            }
            if textInputFailuresBeforeSuccess > 0 {
                textInputFailuresBeforeSuccess -= 1
                throw Self.coldWakeError
            }
            if let submitTextInputError { throw submitTextInputError }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            if let scripted = dailyScript?.answer(sessionId: sessionId, input: input) { return scripted }
            if let scripted = familyScript?.answer(sessionId: sessionId, input: input) { return scripted }
            guard let response = mockTextInputResponse ?? mockResponse else {
                throw NetworkError.invalidResponse
            }
            return tracksSessionScore ? scoredTextInputResponse(input: input, template: response) : response
        }

        // MARK: - #182 next-question long-poll

        /// Successive `nextQuestion` answers, consumed in call order and clamped
        /// to the last element once exhausted — the shape the awaiting-question
        /// poll needs (still awaiting → question / finished) without wall-clock
        /// races. Empty → falls back to `mockResponse`.
        var nextQuestionResults: [Result<QuizResponse, Error>] = []
        var nextQuestionCallCount = 0
        var capturedNextQuestionAudio: Bool?

        func nextQuestion(sessionId _: String, audio: Bool) async throws -> QuizResponse {
            nextQuestionCallCount += 1
            capturedNextQuestionAudio = audio
            try await simulateNetwork(.nextQuestion)
            if !nextQuestionResults.isEmpty {
                let index = min(nextQuestionCallCount - 1, nextQuestionResults.count - 1)
                return try nextQuestionResults[index].get()
            }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            guard let response = mockResponse else {
                throw NetworkError.invalidResponse
            }
            return response
        }

        var downloadedAudioPaths: [String] = []

        func downloadAudio(from path: String) async throws -> Data {
            downloadedAudioPaths.append(path)
            try await simulateNetwork(.downloadAudio)
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            return mockAudioData ?? Data()
        }

        func endSession(sessionId _: String) async throws {
            endSessionCallCount += 1
            try await simulateNetwork(.endSession)
            if let error = endSessionError { throw error }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
        }

        func extendSession(sessionId _: String, minutes _: Int) async throws {
            try await simulateNetwork(.extendSession)
            if shouldFail {
                throw NetworkError.invalidResponse
            }
        }

        func rateQuestion(sessionId _: String, rating _: Int) async throws {
            try await simulateNetwork(.rateQuestion)
            if shouldFail {
                throw NetworkError.invalidResponse
            }
        }

        func flagQuestion(sessionId _: String, reason _: String?) async throws {
            try await simulateNetwork(.flagQuestion)
            if shouldFail {
                throw NetworkError.invalidResponse
            }
        }

        func transcribeDictation(audioWAV: Data, language: String) async throws -> String {
            capturedDictationUploads.append((audioWAV.count, language))
            try await simulateNetwork(.transcribeDictation)
            if let dictationError { throw dictationError }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            return dictationTranscript
        }

        /// #132 E recap narration: records each chunk so tests can assert what
        /// would have been spoken (and that nothing is spoken in per-question mode).
        func synthesizeSpeech(text: String, language _: String?) async throws -> Data {
            synthesizedTexts.append(text)
            try await simulateNetwork(.synthesizeSpeech)
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            return Data("mock-tts".utf8)
        }

        func getUsage() async throws -> UsageInfo {
            getUsageCallCount += 1
            try await simulateNetwork(.getUsage)
            if getUsageFailuresBeforeSuccess > 0 {
                getUsageFailuresBeforeSuccess -= 1
                throw getUsageError ?? NetworkError.invalidResponse
            }
            if let getUsageError {
                throw getUsageError
            }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
            if !stubbedUsageSequence.isEmpty {
                return stubbedUsageSequence.removeFirst()
            }
            if let stubbedUsage {
                return stubbedUsage
            }
            return UsageInfo(
                userId: "mock-subject",
                isPremium: false,
                questionsUsed: 30,
                questionsLimit: 100,
                remaining: 70,
                resetsAt: ISO8601DateFormatter().string(from: Date().addingTimeInterval(12 * 86400)),
                subscriptionStatus: "none",
                creditBalance: 0
            )
        }

        func syncEntitlements() async throws {
            syncEntitlementsCallCount += 1
            try await simulateNetwork(.syncEntitlements)
            if syncEntitlementsFailuresBeforeSuccess > 0 {
                syncEntitlementsFailuresBeforeSuccess -= 1
                throw syncEntitlementsError ?? NetworkError.invalidResponse
            }
            if let syncEntitlementsError {
                throw syncEntitlementsError
            }
            if shouldFail {
                throw NetworkError.invalidResponse
            }
        }

        /// #51: every analytics batch posted, in order (failed attempts included).
        var postedAnalyticsBatches: [AnalyticsBatch] = []
        /// How many analytics posts throw before one succeeds.
        var analyticsPostFailures = 0

        func postAnalyticsEvents(_ batch: AnalyticsBatch) async throws {
            postedAnalyticsBatches.append(batch)
            try await simulateNetwork(.postAnalyticsEvents)
            if analyticsPostFailures > 0 {
                analyticsPostFailures -= 1
                throw NetworkError.invalidResponse
            }
        }
    }
#endif
