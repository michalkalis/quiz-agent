//
//  ThinkCommandHintsTests.swift
//  HangsTests
//
//  #251 (founder, TF 1.3 b94, 2026-11-27): the teaching schedule of the
//  command hints: the first 3 questions of the first quizzes, then ever more
//  rarely (quiz 10, 20, 40…). #257.2 removed the on-screen word strip; the
//  schedule still decides when the spoken tips (`VoiceTips`) play.
//

import Foundation
@testable import Hangs
import Testing

@Suite("#251 command words during Think")
@MainActor
struct ThinkCommandHintsTests {
    /// WHY: teach first, then fade. A player sees the words while learning
    /// and meets them again now and then, instead of on every question forever.
    @Test("quizzes 1 to 3, then 10, 20, 40, 80 teach; the rest do not")
    func schedule() {
        let teaching = (1 ... 100).filter(ThinkCommandHints.isTeachingQuiz)
        #expect(teaching == [1, 2, 3, 10, 20, 40, 80])
        #expect(!ThinkCommandHints.isTeachingQuiz(0))
        #expect(ThinkCommandHints.isTeachingQuiz(160))
    }

    @Test("only the first 3 questions of a teaching quiz name the words")
    func firstThreeQuestions() {
        #expect((1 ... 3).allSatisfy { ThinkCommandHints.showsWords(quizOrdinal: 1, questionNumber: $0) })
        #expect(!ThinkCommandHints.showsWords(quizOrdinal: 1, questionNumber: 4))
        #expect(!ThinkCommandHints.showsWords(quizOrdinal: 5, questionNumber: 1))
    }
}
