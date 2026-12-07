//
//  RoomViewModel+QuestionReport.swift
//  Hangs
//
//  #255: reporting a question from a game together. Opening the report sheet
//  only counts the event: unlike solo, nothing is held or paused (pause
//  belongs to the host alone, and the room's clocks run on the server).
//

import Foundation

extension RoomViewModel {
    /// The room id and question a report from this screen would carry; nil
    /// when no question is on screen.
    var reportTarget: (roomId: String, question: Question)? {
        guard let roomId = state?.roomId ?? created?.roomId, let question else { return nil }
        return (roomId, question)
    }

    func questionReportOpened(screen: QuestionReportScreen) {
        analytics.track(.questionReportOpened(screen: screen))
    }
}
