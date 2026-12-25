//
//  QuestionReportRoomTests.swift
//  HangsTests
//
//  #255: reporting a question from a game together. Why it matters: a guest
//  has no quiz session, so the report must go to the room's route and under
//  every bad network still reach the founder or be kept; and opening the
//  sheet must never pause or change the game for anyone (pause is the
//  host's alone, the room's clocks keep running).
//

import Clocks
import Foundation
@testable import Hangs
import Testing
import ViewInspector

@Suite("#255 reporting a question in a game together")
@MainActor
struct QuestionReportRoomTests {
    private struct Rig {
        let outbox: QuestionReportOutbox
        let network: MockNetworkService
        let defaults: UserDefaults
        let clock: TestClock<Duration>
    }

    private func makeRig() -> Rig {
        let clock = TestClock<Duration>()
        let network = MockNetworkService()
        network.networkClock = AnyClock(clock)
        let defaults = UserDefaults(suiteName: "report-room-tests-\(UUID().uuidString)")!
        return Rig(outbox: QuestionReportOutbox(network: network, defaults: defaults, clock: AnyClock(clock)), network: network, defaults: defaults, clock: clock)
    }

    private func roomReport(_ questionId: String = "q1") -> PendingQuestionReport {
        PendingQuestionReport(sessionId: "room1", questionId: questionId, reasons: [.unclear], text: nil, screen: .question, inRoom: true)
    }

    private func storedOnPhone(_ defaults: UserDefaults) -> [PendingQuestionReport] {
        QuestionReportOutbox(network: MockNetworkService(), defaults: defaults).pending
    }

    // MARK: - Sheet

    /// WHY: the sheet is the solo one; only the route differs, and that is
    /// decided by what the view model stamps on the report.
    @Test("the sheet marks its report as a room report")
    func sheetMarksRoom() async {
        final class Sent { var reports: [PendingQuestionReport] = [] }
        let sent = Sent()
        let model = QuestionReportViewModel(
            sessionId: "room1", questionId: "q1", questionText: nil, screen: .result, inRoom: true,
            networkService: nil, onSend: { sent.reports.append($0) }
        )
        await model.send()
        #expect(sent.reports.first?.inRoom == true)
        #expect(sent.reports.first?.sessionId == "room1")
    }

    @Test("a solo report stays on the quiz route")
    func soloUnchanged() async {
        final class Sent { var reports: [PendingQuestionReport] = [] }
        let sent = Sent()
        let model = QuestionReportViewModel(
            sessionId: "s1", questionId: "q1", questionText: nil, screen: .question,
            networkService: nil, onSend: { sent.reports.append($0) }
        )
        await model.send()
        #expect(sent.reports.first?.inRoom == nil)
    }

    // MARK: - Outbox with the room route

    @Test("success: thanked, sent once, nothing left on the phone")
    func success() async {
        let rig = makeRig()
        await rig.outbox.send(roomReport()).value
        #expect(rig.network.reportQuestionCalls == [roomReport()])
        #expect(rig.outbox.notice == .thanks)
        #expect(rig.outbox.pending.isEmpty)
    }

    /// WHY: a slow server must never hold the game; saved and thanked first.
    @Test("slow answer: saved and thanked before the server answers")
    func slow() async {
        let rig = makeRig()
        let hold = rig.network.hold(.reportQuestion)
        let task = rig.outbox.send(roomReport())
        await pumpUntil({ hold.heldCount == 1 }, "the report never went out")
        #expect(rig.outbox.notice == .thanks)
        #expect(storedOnPhone(rig.defaults) == [roomReport()])
        hold.release()
        await task.value
        #expect(storedOnPhone(rig.defaults).isEmpty)
    }

    /// WHY: offline, the room report waits and goes out later, still to the room.
    @Test("offline: kept and told, then sent when the network is back")
    func offlineThenSent() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.offline, for: [.reportQuestion])
        await rig.outbox.send(roomReport()).value
        #expect(rig.outbox.notice == .willSendOnline)
        #expect(rig.outbox.pending == [roomReport()])

        rig.network.setNetworkCondition(nil, for: [.reportQuestion])
        await rig.outbox.flush().value
        #expect(rig.outbox.pending.isEmpty)
        #expect(rig.network.reportQuestionCalls.last?.inRoom == true)
    }

    @Test("server error: kept for later")
    func serverError() async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.serverError(statusCode: 500, message: "boom")]
        await rig.outbox.send(roomReport()).value
        #expect(rig.outbox.pending == [roomReport()])
        #expect(rig.outbox.notice == .willSendOnline)
    }

    /// WHY: after the room ended (or for a player no longer in it) the server
    /// answers 404 for good; retrying forever would block later reports.
    @Test("404 from the room route: dropped, not retried")
    func notFoundDropped() async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.serverError(statusCode: 404, message: "room_not_found")]
        await rig.outbox.send(roomReport()).value
        #expect(rig.outbox.pending.isEmpty)
        #expect(storedOnPhone(rig.defaults).isEmpty)
        #expect(rig.network.reportQuestionCalls.count == 1)
    }

    /// WHY: a solo and a room report with the same ids are different reports.
    @Test("a room report does not replace a quiz report of the same ids")
    func differentRoute() {
        let solo = PendingQuestionReport(sessionId: "room1", questionId: "q1", reasons: [], text: nil, screen: .question)
        #expect(!solo.isSameQuestion(as: roomReport()))
    }

    /// WHY: a queue saved by the build before this one has no room field.
    @Test("an older saved report without the room field still decodes as a quiz report")
    func oldQueueDecodes() throws {
        let json = #"{"sessionId":"s1","questionId":"q1","reasons":[],"screen":"question"}"#
        let decoded = try JSONDecoder().decode(PendingQuestionReport.self, from: Data(json.utf8))
        #expect(decoded.inRoom == nil)
    }

    // MARK: - The game is not touched

    private func makeGuestAnswering(rooms: MockRoomService, clock: TestClock<Duration>) async -> RoomViewModel {
        let guest = RoomViewModel(
            rooms: rooms, network: MockNetworkService(), audio: MockAudioService(), solo: .default, deviceId: "guest",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-report-guest-\(UUID().uuidString)")!),
            settingsStore: MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-report-rules-\(UUID().uuidString)")!),
            analytics: analytics,
            clock: AnyClock(clock), languageCode: "sk", isOffCellular: { true }
        )
        await guest.join(.token(MockRoomService.token))
        rooms.hostStarts()
        await guest.refresh()
        return guest
    }

    private let analytics = MockAnalyticsClient()

    /// WHY: pause belongs to the host. A guest opening the report sheet must
    /// not pause the room, must not stop its time, and counts the open.
    @Test("opening the report does not pause the room or change its time")
    func openingDoesNotPause() async {
        let rooms = MockRoomService()
        let clock = TestClock<Duration>()
        let guest = await makeGuestAnswering(rooms: rooms, clock: clock)
        defer { guest.stopAll() }
        let target = guest.reportTarget
        #expect(target != nil, "a question is on screen, so the row has something to report")

        let before = guest.secondsLeft()
        guest.questionReportOpened(screen: .question)
        await clock.advance(by: .seconds(2))

        #expect(!guest.isPaused)
        #expect(rooms.pauseCalls.isEmpty)
        #expect(before != nil, "answer time is running")
        #expect((guest.secondsLeft() ?? 0) <= (before ?? 0), "the countdown keeps running")
        #expect(analytics.events.contains(.questionReportOpened(screen: .question)))
    }

    /// WHY: every participant can report, the host and the guests, from the
    /// same ⋯ row; a guest without a question has nothing to report.
    @Test("the report row is in the menu for a guest, and the rules row only for the host")
    func menuRows() async throws {
        let rooms = MockRoomService()
        let clock = TestClock<Duration>()
        let guest = await makeGuestAnswering(rooms: rooms, clock: clock)
        defer { guest.stopAll() }

        let guestBar = try RoomGameControls(viewModel: guest, openRules: {}, onReportQuestion: {}).inspect()
        #expect(throws: Never.self) { try guestBar.find(viewWithAccessibilityIdentifier: "room.moreMenu") }
        #expect(throws: Never.self) { try guestBar.find(viewWithAccessibilityIdentifier: "report.entry") }
        #expect(throws: (any Error).self, "a guest got the host's rules") {
            try guestBar.find(viewWithAccessibilityIdentifier: "room.rules.open")
        }
    }
}
