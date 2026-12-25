//
//  AudioSessionSwitchTests.swift
//  HangsTests
//
//  Sentry CARQUIZ-X: after a quiz, the switch to the quiet Home session froze
//  the app for ~4 s, because `setCategory` / `setActive` waited on the audio
//  daemon on the main thread. A held switcher stands in for a busy daemon.
//

import AVFoundation
import Foundation
@testable import Hangs
import os
import Testing

/// A switch blocks its thread until `release()`, like the real calls do while
/// the audio daemon is busy. A switch on the main thread is only recorded,
/// never held: holding it there would freeze the test that must release it.
private final class HeldSessionSwitcher: AudioSessionSwitching {
    private struct State {
        var applied: [AudioService.SessionConfiguration] = []
        var onMainThread = 0
    }

    private let state = OSAllocatedUnfairLock(initialState: State())
    private let gate = DispatchSemaphore(value: 0)
    private let holds: Bool
    let entered: AsyncStream<Void>
    private let enteredContinuation: AsyncStream<Void>.Continuation

    init(holds: Bool = true) {
        self.holds = holds
        (entered, enteredContinuation) = AsyncStream<Void>.makeStream()
    }

    func apply(_ configuration: AudioService.SessionConfiguration) throws {
        let onMain = Thread.isMainThread
        state.withLock {
            $0.applied.append(configuration)
            if onMain { $0.onMainThread += 1 }
        }
        enteredContinuation.yield()
        // Safety net only, so a broken build fails instead of hanging the run.
        if holds, !onMain { _ = gate.wait(timeout: .now() + 30) }
    }

    func release() { gate.signal() }
    var applied: [AudioService.SessionConfiguration] { state.withLock { $0.applied } }
    var switchesOnMainThread: Int { state.withLock { $0.onMainThread } }
}

@MainActor
private final class Flag { var value = false }

@Suite("Audio session switch off the main thread (CARQUIZ-X)")
@MainActor
struct AudioSessionSwitchTests {
    @Test("the quiet switch runs off the main thread, and its caller waits for it without blocking")
    func quietSwitchDoesNotBlockMainThread() async throws {
        let switcher = HeldSessionSwitcher()
        let service = AudioService(notificationCenter: NotificationCenter(), sessionSwitcher: switcher)
        var entered = switcher.entered.makeAsyncIterator()
        let done = Flag()

        let setup = Task {
            try await service.setupQuietListeningSession()
            done.value = true
        }
        _ = await entered.next()

        // The switch is held, as by a busy audio daemon, and this main-actor
        // code still runs: the UI would keep answering touches.
        #expect(switcher.switchesOnMainThread == 0, "a switch on the main thread froze Home for ~4 s (CARQUIZ-X)")
        #expect(!done.value, "the caller starts its listener only after the switch, so it must still wait")

        switcher.release()
        try await setup.value
        #expect(done.value)
        #expect(switcher.applied == [AudioService.quietListeningConfiguration])
    }

    @Test("a quiet switch while the quiet session is active does no session work")
    func redundantQuietSwitchIsSkipped() async throws {
        let switcher = HeldSessionSwitcher(holds: false)
        let center = NotificationCenter()
        let service = AudioService(notificationCenter: center, sessionSwitcher: switcher)

        try await service.setupQuietListeningSession()
        // Every later window sync on Home / set end lands here: nothing to do.
        try await service.setupQuietListeningSession()
        #expect(switcher.applied.count == 1)

        // An interruption deactivates the session, so the quiet session is no
        // longer valid and the next call must switch again.
        center.post(Notification(
            name: AVAudioSession.interruptionNotification,
            object: AVAudioSession.sharedInstance(),
            userInfo: [AVAudioSessionInterruptionTypeKey: NSNumber(value: AVAudioSession.InterruptionType.began.rawValue)]
        ))
        await pumpUntil({ !service.isSessionActive }, "the interruption must mark the session inactive")
        try await service.setupQuietListeningSession()
        #expect(switcher.applied.count == 2)
    }

    @Test("a skipped quiet switch still waits for the switch in flight")
    func skippedSwitchWaitsForTheOneInFlight() async throws {
        let switcher = HeldSessionSwitcher()
        let service = AudioService(notificationCenter: NotificationCenter(), sessionSwitcher: switcher)
        var entered = switcher.entered.makeAsyncIterator()
        let secondDone = Flag()

        let first = Task { try await service.setupQuietListeningSession() }
        _ = await entered.next()
        let second = Task {
            try await service.setupQuietListeningSession()
            secondDone.value = true
        }
        for _ in 0 ..< 50 {
            await Task.yield()
        }

        // Returning now would start the second caller's listener under a
        // session that is not switched yet.
        #expect(!secondDone.value)

        switcher.release()
        try await first.value
        try await second.value
        #expect(secondDone.value)
        #expect(switcher.applied.count == 1, "the second call does no session work of its own")
    }

    @Test("a switch requested later is never overtaken by an earlier one finishing late")
    func switchesRunInRequestOrder() async throws {
        let switcher = HeldSessionSwitcher()
        let queue = AudioSessionQueue(switcher: switcher)
        var entered = switcher.entered.makeAsyncIterator()
        let quiet = AudioService.quietListeningConfiguration
        let quiz = AudioService.quizSessionConfiguration(for: .default)

        let early = Task { try await queue.apply(quiet) }
        _ = await entered.next()
        let late = Task { try await queue.apply(quiz) }
        for _ in 0 ..< 50 {
            await Task.yield()
        }
        #expect(switcher.applied == [quiet], "the later switch must wait for the earlier one")

        switcher.release()
        _ = await entered.next()
        switcher.release()
        try await early.value
        try await late.value
        #expect(switcher.applied == [quiet, quiz], "the session must end in the configuration requested last")
    }
}
