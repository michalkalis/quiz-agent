//
//  AppScreen+QuestionReport.swift
//  HangsTests
//
//  #255 (players can report a problem with a question): the report sheet
//  empty, the sheet with two reasons ticked and a note, and the thank-you
//  that appears over the question after Send.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeQuestionReport() -> AnyView {
        switch self {
        case .questionReportSheet: AnyView(QuestionReportSheet(viewModel: Self.reportModel()))
        case .questionReportSheetFilled:
            AnyView(QuestionReportSheet(viewModel: Self.reportModel(
                reasons: [.wrongFact, .source],
                text: "V zdroji je iný rok, 1989."
            )))
        case .questionReportThanks: Self.reportThanks()
        case .resultAcceptOffer: Self.acceptResult(accepted: false)
        case .resultAccepted: Self.acceptResult(accepted: true)
        default: preconditionFailure("\(self) is not a question report screen")
        }
    }

    private static func reportModel(reasons: [QuestionReportReason] = [], text: String = "") -> QuestionReportViewModel {
        let model = QuestionReportViewModel(
            sessionId: "s1",
            questionId: "q1",
            questionText: "V ktorom roku padol Berlínsky múr?",
            screen: .question,
            networkService: nil,
            // Shows the Dictate button as on a phone with a microphone.
            voice: FeedbackVoiceServices(audioService: MockAudioService(), isQuizRecording: { false }, languageCode: "sk"),
            onSend: { _ in }
        )
        reasons.forEach(model.toggle)
        model.text = text
        return model
    }

    /// The question screen as the player sees it right after Send: the
    /// sheet is gone and the thank-you sits at the top (the app hosts it
    /// over the whole window, `ContentView`).
    private static func reportThanks() -> AnyView {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.settings.silentMode = true
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Question.previewMCQ
        vm.quizState = .askingQuestion
        return AnyView(
            NavigationStack {
                QuestionView(viewModel: vm, showsProvenance: false)
            }
            .overlay(alignment: .top) {
                QuestionReportNoticeView(notice: .thanks)
            }
        )
    }

    /// #255.5: the wrong-answer result right after Send of a report that said
    /// the answer should have counted; `accepted` = after the player took the point.
    private static func acceptResult(accepted: Bool) -> AnyView {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.settings.silentMode = true
        vm.currentSession = Fixtures.makeActiveSession(language: "sk")
        let question = Question.preview
        let evaluation = Evaluation(
            userAnswer: "Gerlach", result: .incorrect, points: 0.0,
            correctAnswer: "Gerlachovský štít", questionId: question.id, explanation: question.explanation
        )
        vm.quizState = .showingResult(question: question, evaluation: evaluation)
        if accepted {
            vm.acceptedEvaluations[question.id] = Evaluation(
                userAnswer: "Gerlach", result: .correct, points: 1.0,
                correctAnswer: "Gerlachovský štít", questionId: question.id, explanation: question.explanation
            )
        } else {
            vm.acceptAnswerOffer = .offered(questionId: question.id)
        }
        return AnyView(ResultView(viewModel: vm, debugSurfaces: false))
    }
}
