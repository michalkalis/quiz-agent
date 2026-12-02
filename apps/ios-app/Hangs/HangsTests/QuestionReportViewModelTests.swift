//
//  QuestionReportViewModelTests.swift
//  HangsTests
//
//  #255: the report sheet's state. Several reasons can be ticked, the note
//  is optional, and what goes to the server fits its contract (reason keys,
//  at most 500 code points of text, the question captured when the sheet
//  opened).
//

import Foundation
@testable import Hangs
import Testing

@Suite("#255 report sheet: reasons, optional note, what is sent")
@MainActor
struct QuestionReportViewModelTests {
    private final class Sent {
        var reports: [PendingQuestionReport] = []
    }

    private func makeModel(screen: QuestionReportScreen = .question, sent: Sent = Sent()) -> QuestionReportViewModel {
        QuestionReportViewModel(
            sessionId: "s1",
            questionId: "q1",
            questionText: "Which city is the capital of Italy?",
            screen: screen,
            networkService: nil,
            onSend: { sent.reports.append($0) }
        )
    }

    /// WHY: a report without a reason cannot be counted on the founder's page,
    /// so Send stays off until one is ticked.
    @Test("Send needs at least one reason")
    func needsReason() {
        let model = makeModel()
        #expect(!model.canSend)
        #expect(model.report == nil)
        model.toggle(.unclear)
        #expect(model.canSend)
        model.toggle(.unclear)
        #expect(!model.canSend, "a second tap must untick")
    }

    /// WHY: founder decision, "pokojne aj viac": several reasons at once,
    /// sent with the server's exact keys in the sheet's order.
    @Test("several reasons go out as the server's keys, in the sheet's order")
    func severalReasons() async {
        let sent = Sent()
        let model = makeModel(screen: .result, sent: sent)
        model.toggle(.repeated)
        model.toggle(.wrongFact)
        model.toggle(.source)

        await model.send()

        #expect(sent.reports.count == 1)
        #expect(sent.reports.first?.reasons.map(\.rawValue) == ["wrong_fact", "source", "repeated"])
        #expect(sent.reports.first?.screen == .result)
        #expect(sent.reports.first?.questionId == "q1")
        #expect(sent.reports.first?.text == nil, "an empty note is no text")
    }

    /// WHY: the server refuses more than 500 code points with a 422, and a
    /// 422 drops the report. An emoji is several code points, so the cap is
    /// counted in code points, never in characters.
    @Test("the note is trimmed and capped at 500 code points")
    func noteCapped() {
        let model = makeModel()
        model.toggle(.language)
        model.text = "  " + String(repeating: "👍🏽", count: 300) + "  "
        let text = model.report?.text ?? ""
        #expect(text.unicodeScalars.count <= PendingQuestionReport.textLimit)
        #expect(text.unicodeScalars.count == 500)
        #expect(!text.hasPrefix(" "))
    }

    /// The eight keys the server's `ReportReason` literal accepts
    /// (apps/quiz-agent/app/api/routes/question_reports.py).
    @Test("the eight reasons match the server's keys")
    func serverKeys() {
        #expect(QuestionReportReason.allCases.map(\.rawValue) == [
            "wrong_fact", "source", "answer_rejected", "unclear",
            "many_answers", "gives_away", "language", "repeated",
        ])
    }
}
