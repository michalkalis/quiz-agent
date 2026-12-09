//
//  QuestionReportEntry.swift
//  Hangs
//
//  #255: how the question and result screens build a report sheet. Passed
//  down from ContentView as an optional value (the `QuestionRatingEntry`
//  pattern), so the screens stay hostable bare in tests: no entry = no row.
//  Unlike rating it has no build-channel gate; every variant shows it.
//

import SwiftUI

struct QuestionReportEntry {
    let makeViewModel: @MainActor (_ questionId: String, _ questionText: String?, _ screen: QuestionReportScreen) -> QuestionReportViewModel?
}

/// Identifiable holder for `.sheet(item:)`: the view model keeps its identity
/// across redraws, so a typed note survives them.
struct QuestionReportPresentation: Identifiable {
    let id = UUID()
    let viewModel: QuestionReportViewModel
}

@MainActor
extension AppState {
    /// The same sheet for a game together: the report goes to the room's
    /// route, and opening it never touches the game. Dictation is blocked
    /// while the player's own voice answer is being recorded.
    func makeQuestionReportEntry(for room: RoomViewModel) -> QuestionReportEntry {
        let outbox = questionReportOutbox
        let networkService = self.networkService
        let audioService = self.audioService
        return QuestionReportEntry { [weak room] questionId, questionText, screen in
            guard let room, let roomId = room.reportTarget?.roomId else { return nil }
            let voice = FeedbackVoiceServices(
                audioService: audioService,
                isQuizRecording: { [weak room] in room?.voicePhase != .idle },
                languageCode: room.solo.language
            )
            return QuestionReportViewModel(
                sessionId: roomId,
                questionId: questionId,
                questionText: questionText,
                screen: screen,
                inRoom: true,
                networkService: networkService,
                voice: voice,
                onSend: { outbox.send($0) }
            )
        }
    }

    /// The report sheet for the live quiz: dictation on the SAME audio
    /// services the answers use, Send into the app's one outbox. Only the
    /// quiz's own session can be reported; without one there is no row.
    func makeQuestionReportEntry(for quizViewModel: QuizViewModel) -> QuestionReportEntry {
        let outbox = questionReportOutbox
        let networkService = self.networkService
        let voice = makeFeedbackVoice(for: quizViewModel)
        return QuestionReportEntry { [weak quizViewModel] questionId, questionText, screen in
            guard let sessionId = quizViewModel?.currentSession?.id else { return nil }
            return QuestionReportViewModel(
                sessionId: sessionId,
                questionId: questionId,
                questionText: questionText,
                screen: screen,
                networkService: networkService,
                voice: voice,
                onSend: { [weak quizViewModel] report in
                    // #255 step 255.5: the thank-you then lives on the result
                    // screen and carries the "Give me the point" button.
                    let offersPoint = quizViewModel?.acceptAnswerApplies(to: report) == true
                    if offersPoint { quizViewModel?.offerAcceptAnswer(for: report) }
                    outbox.send(report, showsThanks: !offersPoint)
                }
            )
        }
    }
}
