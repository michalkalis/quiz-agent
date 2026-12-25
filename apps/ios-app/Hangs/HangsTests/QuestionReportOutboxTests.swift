//
//  QuestionReportOutboxTests.swift
//  HangsTests
//
//  #255 (players can report a problem with a question): Send closes the
//  sheet at once and the report goes out in the background. Under every bad
//  network the report is kept on the phone and sent later, never lost
//  silently and never holding the game; what the server can never take is
//  dropped, and a limit is said once, not retried in a loop (#235 rule).
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("#255 question reports wait on the phone until the server has them")
@MainActor
struct QuestionReportOutboxTests {
    private struct Rig {
        let outbox: QuestionReportOutbox
        let network: MockNetworkService
        let defaults: UserDefaults
        let clock: TestClock<Duration>
    }

    private func makeRig(defaults: UserDefaults? = nil, network: MockNetworkService = MockNetworkService()) -> Rig {
        let clock = TestClock()
        network.networkClock = AnyClock(clock)
        let defaults = defaults ?? UserDefaults(suiteName: "report-tests-\(UUID().uuidString)")!
        let outbox = QuestionReportOutbox(network: network, defaults: defaults, clock: AnyClock(clock))
        return Rig(outbox: outbox, network: network, defaults: defaults, clock: clock)
    }

    private func report(_ questionId: String = "q1", reasons: [QuestionReportReason] = [.wrongFact, .source], text: String? = "Paris is not in Italy") -> PendingQuestionReport {
        PendingQuestionReport(sessionId: "s1", questionId: questionId, reasons: reasons, text: text, screen: .question)
    }

    @MainActor
    private final class Flag {
        var isSet = false
    }

    /// What a fresh launch of the app would find on the phone.
    private func storedOnPhone(_ defaults: UserDefaults) -> [PendingQuestionReport] {
        QuestionReportOutbox(network: MockNetworkService(), defaults: defaults).pending
    }

    // MARK: - Good network

    /// WHY: the founder's flow. One tap on Send, the server has it, the
    /// player sees the thank-you and nothing waits on the phone.
    @Test("a sent report shows the thank-you and leaves nothing on the phone")
    func sentReport() async {
        let rig = makeRig()
        await rig.outbox.send(report()).value

        #expect(rig.network.reportQuestionCalls == [report()])
        #expect(rig.outbox.notice == .thanks)
        #expect(rig.outbox.pending.isEmpty)
        #expect(storedOnPhone(rig.defaults).isEmpty, "a sent report would go out again on the next launch")
    }

    /// WHY: the thank-you goes away by itself (founder: no screen to close).
    /// At the shipped boundary: still there just before, gone after.
    @Test("the thank-you fades by itself after its time")
    func noticeFades() async {
        let rig = makeRig()
        await rig.outbox.send(report()).value

        await rig.clock.advance(by: .milliseconds(2499))
        #expect(rig.outbox.notice == .thanks)
        await rig.clock.advance(by: .milliseconds(2))
        await pumpUntil({ rig.outbox.notice == nil }, "the thank-you never went away")
    }

    // MARK: - Slow and bad network

    /// WHY: a slow server must never hold the game. While the call is still
    /// in flight the report is already saved and thanked for.
    @Test("slow answer: the report is saved and thanked before the server answers")
    func slowAnswer() async {
        let rig = makeRig()
        let hold = rig.network.hold(.reportQuestion)
        let task = rig.outbox.send(report())

        await pumpUntil({ hold.heldCount == 1 }, "the report never went out")
        #expect(rig.outbox.notice == .thanks, "the player would wait on the network for the thank-you")
        #expect(storedOnPhone(rig.defaults) == [report()], "an app killed now would lose the report")

        hold.release()
        await task.value
        #expect(storedOnPhone(rig.defaults).isEmpty)
    }

    /// WHY: offline, a timeout, a dropped line, a 5xx or a broken answer all
    /// mean "not stored yet". The report stays on the phone and the player is
    /// told it goes out later; nothing is lost silently.
    @Test("a failed send keeps the report and says it goes out later", arguments: [
        NetworkCondition.offline,
        .timeout,
        .dropped(after: .seconds(1)),
        .serverError(statusCode: 503),
        .serverError(statusCode: 500),
        .malformed,
    ])
    func failedSendKeepsReport(condition: NetworkCondition) async {
        let rig = makeRig()
        rig.network.setNetworkCondition(condition, for: [.reportQuestion])
        let task = rig.outbox.send(report())
        #expect(rig.outbox.notice == .thanks)

        // Time moves a second at a time until the send gave up, so the
        // notice it leaves is still up.
        let done = Flag()
        let watcher = Task { @MainActor in
            await task.value
            done.isSet = true
        }
        for _ in 0 ..< 40 where !done.isSet {
            await rig.clock.advance(by: .seconds(1))
            await Task.yield()
        }
        await watcher.value

        #expect(rig.outbox.notice == .willSendOnline)
        #expect(rig.outbox.pending == [report()])
        #expect(storedOnPhone(rig.defaults) == [report()])
    }

    /// WHY: a 401 (sign-in being refreshed) is no reason to throw the
    /// report away; it waits like an offline one.
    @Test("401 keeps the report")
    func unauthorizedKeeps() async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.serverError(statusCode: 401, message: "Unauthorized")]
        await rig.outbox.send(report()).value
        #expect(rig.outbox.pending == [report()])
    }

    /// WHY: the plan's promise. What could not be sent goes out on the next
    /// app open, and the server answers the unchanged resend with the same
    /// id, so retrying is safe.
    @Test("a kept report goes out on the next app open, same payload, same id")
    func nextLaunchSends() async throws {
        let first = makeRig()
        first.network.setNetworkCondition(.offline, for: [.reportQuestion])
        await first.outbox.send(report()).value

        let relaunch = makeRig(defaults: first.defaults)
        #expect(relaunch.outbox.pending == [report()])
        await relaunch.outbox.flush().value

        #expect(relaunch.network.reportQuestionCalls == [report()], "the resend must be the same report")
        #expect(storedOnPhone(first.defaults).isEmpty)
        let id = try await relaunch.network.reportQuestion(report())
        #expect(try id == (await relaunch.network.reportQuestion(report())))
    }

    /// WHY: "or when the network returns". The network coming back sends
    /// the waiting report without the player doing anything.
    @Test("the network coming back sends the waiting reports")
    func networkReturnSends() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.offline, for: [.reportQuestion])
        await rig.outbox.send(report("q1")).value
        await rig.outbox.send(report("q2")).value
        #expect(rig.outbox.pending.count == 2)

        rig.network.setNetworkCondition(nil, for: [.reportQuestion])
        rig.outbox.networkBecameAvailable()
        await rig.outbox.flush().value

        await pumpUntil({ rig.outbox.pending.isEmpty }, "the waiting reports were not sent")
        #expect(rig.network.reportQuestionCalls.suffix(2).map(\.questionId) == ["q1", "q2"], "oldest first")
    }

    // MARK: - What the server refuses

    /// WHY: 404 (not the player's quiz, or `question_not_in_quiz`) and 422
    /// can never be stored; retrying them forever would block every later
    /// report behind them.
    @Test("404 and 422 drop the report", arguments: [404, 422])
    func refusedIsDropped(status: Int) async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.serverError(statusCode: status, message: "x")]
        await rig.outbox.send(report("q1")).value
        #expect(rig.outbox.pending.isEmpty)
        #expect(storedOnPhone(rig.defaults).isEmpty)
    }

    /// WHY: a dropped report must not hold back the next one in the queue.
    @Test("a dropped report does not stop the ones behind it")
    func dropContinues() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.offline, for: [.reportQuestion])
        await rig.outbox.send(report("q1")).value
        await rig.outbox.send(report("q2")).value
        rig.network.setNetworkCondition(nil, for: [.reportQuestion])
        rig.network.reportQuestionErrors = [NetworkError.serverError(statusCode: 404, message: "question_not_in_quiz")]

        await rig.outbox.flush().value
        #expect(rig.outbox.pending.isEmpty)
        #expect(rig.network.reportQuestionCalls.last?.questionId == "q2")
    }

    /// WHY: the daily limit is said briefly and the report is not kept, so
    /// the app never keeps hitting a closed door.
    @Test("429 daily limit: told once, dropped, not retried")
    func dailyLimit() async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.reportLimit(daily: true)]
        await rig.outbox.send(report()).value

        #expect(rig.outbox.notice == .limitDaily)
        #expect(rig.outbox.pending.isEmpty)
        await rig.clock.advance(by: .seconds(600))
        #expect(rig.network.reportQuestionCalls.count == 1, "retried in a loop")
    }

    /// WHY: the minute limit passes, so the report is kept for the next app
    /// open, but nothing retries it on its own meanwhile.
    @Test("429 minute limit: told once, kept, no retry loop")
    func minuteLimit() async {
        let rig = makeRig()
        rig.network.reportQuestionErrors = [NetworkError.reportLimit(daily: false)]
        await rig.outbox.send(report()).value

        #expect(rig.outbox.notice == .limitMinute)
        #expect(rig.outbox.pending == [report()])
        await rig.clock.advance(by: .seconds(600))
        #expect(rig.network.reportQuestionCalls.count == 1, "retried in a loop")
    }

    // MARK: - The queue

    /// WHY: the server keeps one report per player and question; a second
    /// report of the same question replaces the first on the phone too.
    @Test("a new report of the same question replaces the waiting one")
    func replaceSameQuestion() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.offline, for: [.reportQuestion])
        await rig.outbox.send(report(reasons: [.unclear])).value
        await rig.outbox.send(report(reasons: [.language], text: nil)).value
        #expect(rig.outbox.pending == [report(reasons: [.language], text: nil)])
    }

    /// WHY: the phone keeps at most 20; past that the oldest goes, so a long
    /// time offline cannot grow the queue without end.
    @Test("at most 20 reports wait; the oldest goes first")
    func capacity() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.offline, for: [.reportQuestion])
        for index in 0 ... 21 {
            await rig.outbox.send(report("q\(index)")).value
        }
        #expect(rig.outbox.pending.count == QuestionReportOutbox.capacity)
        #expect(rig.outbox.pending.first?.questionId == "q2")
    }
}
