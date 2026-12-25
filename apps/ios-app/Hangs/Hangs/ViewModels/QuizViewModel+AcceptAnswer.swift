//
//  QuizViewModel+AcceptAnswer.swift
//  Hangs
//
//  #255 step 255.5 (players can report a problem with a question): after a
//  report that says "My answer should have counted", the thank-you on the
//  result screen carries one button to take the point (founder 2026-12-09):
//  no limit per quiz; the result then reads as right with a small mark, the
//  final summary counts it as an ordinary right answer without one.
//

import Foundation

/// Where the offer stands for one question's result.
enum AcceptAnswerOfferState: Equatable {
    case none
    case offered(questionId: String)
    /// The call is in flight: the button shows progress and cannot be tapped again.
    case taking(questionId: String)
    /// The call failed (network, timeout, 5xx): the line says so and the button retries.
    case failed(questionId: String)

    var questionId: String? {
        switch self {
        case .none: nil
        case let .offered(id), let .taking(id), let .failed(id): id
        }
    }
}

extension QuizViewModel {
    /// Whether the thank-you for `report` carries the point button. The one
    /// place the offer conditions are applied to the live quiz.
    func acceptAnswerApplies(to report: PendingQuestionReport) -> Bool {
        AcceptAnswerOffer.applies(
            report: report,
            resultQuestionId: resultQuestion?.id,
            verdict: resultEvaluation?.result,
            isDailyChallenge: activeDaily != nil
        )
    }

    func offerAcceptAnswer(for report: PendingQuestionReport) {
        acceptAnswerOffer = .offered(questionId: report.questionId)
    }

    /// The offer to show now: only while the result of its own question is on screen.
    var visibleAcceptAnswerOffer: AcceptAnswerOfferState? {
        guard let id = acceptAnswerOffer.questionId, id == resultQuestion?.id else { return nil }
        return acceptAnswerOffer
    }

    /// Whether the result on screen is one the player took the point for.
    var resultIsSelfAccepted: Bool {
        resultQuestion.map { acceptedEvaluations[$0.id] != nil } ?? false
    }

    /// The button. A tap while the call runs does nothing.
    @discardableResult
    func acceptAnswer() -> Task<Void, Never>? {
        guard let offer = visibleAcceptAnswerOffer,
              let questionId = offer.questionId,
              offer != .taking(questionId: questionId),
              let sessionId = currentSession?.id,
              let evaluation = resultEvaluation
        else { return nil }
        let number = recapEntries.last?.id
        let scoreBefore = score
        acceptAnswerOffer = .taking(questionId: questionId)
        return Task {
            do {
                let result = try await networkService.acceptAnswer(sessionId: sessionId, questionId: questionId)
                guard result.selfAccepted, result.result == .correct else {
                    refuseAcceptAnswer(questionId: questionId)
                    return
                }
                applyAcceptedAnswer(questionId: questionId, evaluation: evaluation, recapNumber: number, scoreGain: result.score - scoreBefore)
            } catch let NetworkError.serverError(statusCode, _) where statusCode == 409 || statusCode == 404 {
                // Silence is right here: the server says the point cannot be
                // given (not the last graded question, not a miss, daily
                // challenge, not this player's quiz); nothing the player can do.
                refuseAcceptAnswer(questionId: questionId)
            } catch {
                acceptAnswerOffer = .failed(questionId: questionId)
                trackAnalytics(.answerAcceptTapped(outcome: .failed))
            }
        }
    }

    func clearAcceptedAnswers() {
        acceptAnswerOffer = .none
        acceptedEvaluations = [:]
    }

    private func refuseAcceptAnswer(questionId: String) {
        if acceptAnswerOffer.questionId == questionId { acceptAnswerOffer = .none }
        trackAnalytics(.answerAcceptTapped(outcome: .refused))
    }

    /// The score gains what the server added (a later answer may already have
    /// moved the session on, so the gain is added, not the server's total set).
    private func applyAcceptedAnswer(questionId: String, evaluation: Evaluation, recapNumber: Int?, scoreGain: Double) {
        acceptedEvaluations[questionId] = Evaluation(
            userAnswer: evaluation.userAnswer,
            result: .correct,
            points: max(scoreGain, 0),
            correctAnswer: evaluation.correctAnswer,
            questionId: evaluation.questionId,
            explanation: evaluation.explanation,
            headlineAnswer: evaluation.headlineAnswer
        )
        // The offer only exists for the last graded answer, so that is the one
        // recorded in the lifetime stats as wrong.
        quizStats.correctLastAnswerToCorrect(streakBefore: streakBeforeLastAnswer)
        persistenceStore.saveStats(quizStats)
        sessionCorrectCount += 1
        sessionIncorrectCount = max(0, sessionIncorrectCount - 1)
        if let recapNumber { markRecapEntryAccepted(number: recapNumber) }
        if let session = currentSession, let me = session.participants.first {
            var participants = session.participants
            participants[0] = Participant(
                id: me.id, userId: me.userId, displayName: me.displayName,
                score: me.score + scoreGain, answeredCount: me.answeredCount,
                correctCount: me.correctCount + 1, lastAnswer: me.lastAnswer,
                lastResult: me.lastResult, isHost: me.isHost, isReady: me.isReady, joinedAt: me.joinedAt
            )
            currentSession = QuizSession(
                id: session.id, mode: session.mode, phase: session.phase, maxQuestions: session.maxQuestions,
                currentDifficulty: session.currentDifficulty, category: session.category, language: session.language,
                participants: participants, expiresAt: session.expiresAt, createdAt: session.createdAt,
                askedCount: session.askedCount, ageBand: session.ageBand
            )
        }
        acceptAnswerOffer = .none
        trackAnalytics(.answerAcceptTapped(outcome: .ok))
    }
}
