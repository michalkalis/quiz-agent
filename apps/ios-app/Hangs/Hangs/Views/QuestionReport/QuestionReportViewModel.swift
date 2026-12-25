//
//  QuestionReportViewModel.swift
//  Hangs
//
//  #255: the report sheet's state. The reasons to tap and an optional text,
//  typed or dictated on the shared `TextDictation` engine (the #155 rating
//  panel's pattern). Holds no reference to the quiz: sending hands the report
//  to the outbox and nothing about the game changes.
//

import Combine
import Foundation

@MainActor
final class QuestionReportViewModel: ObservableObject, Identifiable {
    typealias MicState = TextDictation.MicState

    @Published var text = ""
    @Published private(set) var selectedReasons: Set<QuestionReportReason> = []

    /// Captured when the sheet opened, so a quiz that moves on underneath can
    /// never point the report at a later question.
    let sessionId: String
    let questionId: String
    let questionText: String?
    let screen: QuestionReportScreen
    /// A game together: `sessionId` is the room id and the report goes to the room's route.
    let inRoom: Bool

    let dictation: TextDictation
    private let voice: FeedbackVoiceServices?
    private let onSend: (PendingQuestionReport) -> Void
    private var dictationChanges: AnyCancellable?

    init(
        sessionId: String,
        questionId: String,
        questionText: String?,
        screen: QuestionReportScreen,
        inRoom: Bool = false,
        networkService: NetworkServiceProtocol?,
        voice: FeedbackVoiceServices? = nil,
        onSend: @escaping (PendingQuestionReport) -> Void
    ) {
        self.sessionId = sessionId
        self.questionId = questionId
        self.questionText = questionText
        self.screen = screen
        self.inRoom = inRoom
        self.voice = voice
        self.onSend = onSend
        dictation = TextDictation(voice: voice, networkService: networkService)
        dictationChanges = dictation.objectWillChange.sink { [weak self] _ in
            self?.objectWillChange.send()
        }
    }

    // MARK: - Reasons

    func toggle(_ reason: QuestionReportReason) {
        if selectedReasons.contains(reason) {
            selectedReasons.remove(reason)
        } else {
            selectedReasons.insert(reason)
        }
    }

    func isSelected(_ reason: QuestionReportReason) -> Bool {
        selectedReasons.contains(reason)
    }

    /// The report as the server takes it (founder 2026-12-03: reasons and
    /// text are both optional, a bare report just flags the question):
    /// reasons in the sheet's order, empty when none is ticked, the text trimmed and capped at the server's 500
    /// code points.
    var report: PendingQuestionReport {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines).prefix(scalars: PendingQuestionReport.textLimit)
        return PendingQuestionReport(
            sessionId: sessionId,
            questionId: questionId,
            reasons: QuestionReportReason.allCases.filter(selectedReasons.contains),
            text: trimmed.isEmpty ? nil : trimmed,
            screen: screen,
            inRoom: inRoom ? true : nil
        )
    }

    /// The sheet closes at once; a dictation still running is finished first
    /// so its words land in the report, then the outbox takes over.
    func send() async {
        await dictation.stop()
        onSend(report)
    }

    // MARK: - Dictation

    var voiceAvailable: Bool { voice != nil }
    var isDictating: Bool { dictation.isDictating }
    var isTranscribing: Bool { dictation.isTranscribing }
    var micButtonDisabled: Bool { dictation.micButtonDisabled }

    func toggleDictation() async {
        if dictation.micState == .dictating {
            await dictation.stop()
            return
        }
        guard let voice else { return }
        await dictation.start(languageCode: voice.languageCode) { [weak self] segment in
            guard let self else { return }
            text = TextDictation.appending(segment, to: text).prefix(scalars: PendingQuestionReport.textLimit)
        }
    }

    func stopDictation() async {
        await dictation.stop()
    }
}
