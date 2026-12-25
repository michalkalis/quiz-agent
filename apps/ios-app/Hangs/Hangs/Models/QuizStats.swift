//
//  QuizStats.swift
//  Hangs
//
//  Persistent quiz statistics for streak and progress tracking
//

import Foundation

/// Cumulative quiz statistics persisted across sessions
struct QuizStats: Codable, Equatable, Sendable {
    var currentStreak: Int
    var bestStreak: Int
    var totalCorrect: Int
    var totalAnswered: Int
    var totalQuizzes: Int

    static let empty = QuizStats(
        currentStreak: 0,
        bestStreak: 0,
        totalCorrect: 0,
        totalAnswered: 0,
        totalQuizzes: 0
    )

    /// Record the result of an answer and update streak
    /// - Parameter isCorrect: Whether the answer was correct (1.0 points)
    mutating func recordAnswer(isCorrect: Bool) {
        totalAnswered += 1
        if isCorrect {
            totalCorrect += 1
            currentStreak += 1
            if currentStreak > bestStreak {
                bestStreak = currentStreak
            }
        } else {
            currentStreak = 0
        }
    }

    /// #255.5: the last recorded answer was wrong, then the player took the
    /// point for it. Leaves the stats as if it had been recorded correct: the
    /// streak continues from what it was before that answer.
    /// - Parameter streakBefore: `currentStreak` just before the wrong answer was recorded
    mutating func correctLastAnswerToCorrect(streakBefore: Int) {
        totalCorrect += 1
        currentStreak = streakBefore + 1
        bestStreak = max(bestStreak, currentStreak)
    }

    /// Record a completed quiz
    mutating func recordQuizCompleted() {
        totalQuizzes += 1
    }

    /// Accuracy percentage (0-100)
    var accuracyPercentage: Double {
        guard totalAnswered > 0 else { return 0 }
        return (Double(totalCorrect) / Double(totalAnswered)) * 100
    }
}
