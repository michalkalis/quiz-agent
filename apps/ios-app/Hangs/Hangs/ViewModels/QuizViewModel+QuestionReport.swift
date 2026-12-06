//
//  QuizViewModel+QuestionReport.swift
//  Hangs
//
//  #255: the report sheet covers the question, so opening it holds the quiz
//  the way Settings does (#240): the think window, the quick game's clock
//  (founder 2026-12-02: the time stops while the sheet is open) and the
//  result's auto-advance stand still, and closing it goes on where it
//  stopped. A pause the player chose stays theirs.
//

import Foundation

extension QuizViewModel {
    func questionReportOpened(screen: QuestionReportScreen) {
        holdQuestionForModal()
        trackAnalytics(.questionReportOpened(screen: screen))
    }

    func questionReportClosed() {
        releaseQuestionAfterModal()
    }
}
