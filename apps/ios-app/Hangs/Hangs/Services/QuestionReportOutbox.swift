//
//  QuestionReportOutbox.swift
//  Hangs
//
//  #255 (players can report a problem with a question): reports wait on the
//  phone until the server has them. The sheet hands a report over and closes
//  at once; the report is saved first, then sent in the background, so a slow
//  or missing network never holds the game. What could not be sent goes out
//  on the next app open or when the network comes back. A resend is safe:
//  the server answers an unchanged report with the same id.
//
//  What the server says decides what happens to a report:
//  - 200: sent, forgotten.
//  - 404 (not this player's quiz, or the question was not in it; for a game
//    together also: the room has ended or the player is no longer in it)
//    and 422: it can never be stored, so it is dropped.
//  - 429 daily limit: dropped, and the player is told; minute limit (or the
//    route's own rate limit): kept for the next app open, never retried in
//    a loop.
//  - Anything else (offline, timeout, 401, 5xx, a broken answer): kept.
//

import Clocks
import Combine
import Foundation
import Network
import os
import SwiftUI

/// The short line that appears over the quiz after a report.
nonisolated enum QuestionReportNotice: Equatable, Sendable {
    case thanks
    case willSendOnline
    case limitDaily
    case limitMinute

    /// How long a notice stays before it fades out by itself.
    static let duration: Duration = .milliseconds(2500)

    var message: String {
        switch self {
        case .thanks:
            String(localized: "Thanks, we'll take a look.", bundle: .interface, locale: .interface, comment: "#255: brief thank-you that fades out after a question report was sent")
        case .willSendOnline:
            String(localized: "I'll send the report when you're online.", bundle: .interface, locale: .interface, comment: "#255: brief note after a question report could not be sent yet (no network or server trouble); it is kept on the phone")
        case .limitDaily:
            String(localized: "That's enough reports for today. Try again tomorrow.", bundle: .interface, locale: .interface, comment: "#255: brief note when the account reached the daily limit of question reports; this report was not kept")
        case .limitMinute:
            String(localized: "Too many reports at once. I'll send this one later.", bundle: .interface, locale: .interface, comment: "#255: brief note when the account sent too many question reports within a minute; this one is kept and sent later")
        }
    }

    /// The same texts as catalog keys, so the line on screen follows the
    /// view's locale like every other `Text` (`message` is for VoiceOver).
    var textKey: LocalizedStringKey {
        switch self {
        case .thanks: "Thanks, we'll take a look."
        case .willSendOnline: "I'll send the report when you're online."
        case .limitDaily: "That's enough reports for today. Try again tomorrow."
        case .limitMinute: "Too many reports at once. I'll send this one later."
        }
    }

    var isThanks: Bool { self == .thanks }
}

@MainActor
final class QuestionReportOutbox: ObservableObject {
    static let defaultsKey = "questionReports.pending"
    /// The plan's cap: more than this waiting means something is wrong with
    /// the network for a long time; the oldest goes first.
    static let capacity = 20

    @Published private(set) var notice: QuestionReportNotice?
    private(set) var pending: [PendingQuestionReport]

    private let network: NetworkServiceProtocol
    private let defaults: UserDefaults
    private let clock: AnyClock<Duration>
    private let noticeDuration: Duration
    private var flushTask: Task<Void, Never>?
    private var noticeTask: Task<Void, Never>?
    private var pathMonitor: NWPathMonitor?

    init(
        network: NetworkServiceProtocol,
        defaults: UserDefaults = .standard,
        clock: AnyClock<Duration> = .continuous,
        noticeDuration: Duration = QuestionReportNotice.duration
    ) {
        self.network = network
        self.noticeDuration = noticeDuration
        self.defaults = defaults
        self.clock = clock
        pending = defaults.data(forKey: Self.defaultsKey)
            .flatMap { try? JSONDecoder().decode([PendingQuestionReport].self, from: $0) } ?? []
    }

    /// The sheet's Send: keep the report, thank the player, send it.
    /// `showsThanks: false` = the result screen shows its own thank-you with
    /// the point button (#255 step 255.5); other notes still come from here.
    @discardableResult
    func send(_ report: PendingQuestionReport, showsThanks: Bool = true) -> Task<Void, Never> {
        pending.removeAll { $0.isSameQuestion(as: report) }
        pending.append(report)
        if pending.count > Self.capacity {
            Logger.network.warning("⚠️ Question report queue full, dropping the oldest")
            pending.removeFirst(pending.count - Self.capacity)
        }
        save()
        if showsThanks { show(.thanks) }
        return flush(reportingFailures: true)
    }

    /// Sends everything waiting, oldest first, and stops at the first report
    /// the server cannot take right now. One flush at a time; a second call
    /// while one runs joins it.
    @discardableResult
    func flush(reportingFailures: Bool = false) -> Task<Void, Never> {
        if let flushTask { return flushTask }
        let task = Task { [weak self] in
            await self?.deliverPending(reportingFailures: reportingFailures)
            self?.flushTask = nil
        }
        flushTask = task
        return task
    }

    /// Flushes whenever the phone gets a usable network back.
    func startWatchingNetwork() {
        guard pathMonitor == nil else { return }
        let monitor = NWPathMonitor()
        monitor.pathUpdateHandler = { [weak self] path in
            guard path.status == .satisfied else { return }
            Task { @MainActor in self?.networkBecameAvailable() }
        }
        monitor.start(queue: DispatchQueue(label: "trubbo.questionReports.path"))
        pathMonitor = monitor
    }

    func networkBecameAvailable() {
        guard !pending.isEmpty else { return }
        flush()
    }

    // MARK: - Sending

    private enum Outcome {
        case sent, dropped, keepAndStop
    }

    private func deliverPending(reportingFailures: Bool) async {
        var tried: [PendingQuestionReport] = []
        while let report = pending.first(where: { !tried.contains($0) }) {
            tried.append(report)
            let outcome = await deliver(report, reportingFailures: reportingFailures)
            if outcome != .keepAndStop {
                // A newer report of the same question saved meanwhile stays.
                pending.removeAll { $0 == report }
                save()
            }
            if outcome == .keepAndStop { return }
        }
    }

    private func deliver(_ report: PendingQuestionReport, reportingFailures: Bool) async -> Outcome {
        do {
            _ = try await network.reportQuestion(report)
            return .sent
        } catch let NetworkError.reportLimit(daily) {
            show(daily ? .limitDaily : .limitMinute)
            return daily ? .dropped : .keepAndStop
        } catch let NetworkError.serverError(statusCode, _) where [404, 422].contains(statusCode) {
            // Silence is right here: a retry can never succeed (a room report
            // after the game ended, or from a player no longer in the room, is
            // refused for good), and the player already got the thank-you.
            Logger.network.warning("⚠️ Question report refused (\(statusCode, privacy: .public)), dropped")
            return .dropped
        } catch let NetworkError.serverError(statusCode, _) where statusCode == 429 {
            show(.limitMinute)
            return .keepAndStop
        } catch {
            Logger.network.info("Question report kept for later: \(error.localizedDescription, privacy: .public)")
            if reportingFailures { show(.willSendOnline) }
            return .keepAndStop
        }
    }

    private func save() {
        defaults.set(try? JSONEncoder().encode(pending), forKey: Self.defaultsKey)
    }

    // MARK: - Notice

    private func show(_ newNotice: QuestionReportNotice) {
        notice = newNotice
        noticeTask?.cancel()
        noticeTask = Task { [weak self, clock, noticeDuration] in
            try? await clock.sleep(for: noticeDuration)
            guard !Task.isCancelled else { return }
            self?.notice = nil
        }
    }
}
