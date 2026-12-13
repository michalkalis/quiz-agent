//
//  AudioSessionQueue.swift
//  Hangs
//
//  Sentry CARQUIZ-X: switching from the quiz session to the quiet Home session
//  froze the app for ~4 s. `setCategory` / `setActive` are synchronous calls
//  into the system audio daemon, and they ran on the main thread. The quiet
//  switch now runs on one serial queue, off the main thread; every other
//  session setup waits for that queue first, so a later request is never
//  overtaken by an earlier one finishing late.
//

@preconcurrency import AVFoundation
import Foundation

/// The blocking `AVAudioSession` calls of one session switch, behind a seam so a
/// test can hold a switch in flight without a live audio daemon.
protocol AudioSessionSwitching: Sendable {
    func apply(_ configuration: AudioService.SessionConfiguration) throws
}

struct SystemAudioSessionSwitcher: AudioSessionSwitching {
    func apply(_ configuration: AudioService.SessionConfiguration) throws {
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(configuration.category, mode: configuration.mode, options: configuration.options)
        try session.setActive(true)
    }
}

/// One serial queue for audio-session switches. Requests run in the order the
/// main actor made them: `apply` enqueues synchronously before it suspends.
final class AudioSessionQueue: Sendable {
    private let queue = DispatchQueue(label: "app.trubbo.audio-session", qos: .userInitiated)
    private let switcher: any AudioSessionSwitching

    init(switcher: any AudioSessionSwitching) {
        self.switcher = switcher
    }

    /// Applies `configuration` off the caller's thread, after every switch
    /// requested before it. The caller is suspended, never blocked.
    func apply(_ configuration: AudioService.SessionConfiguration) async throws {
        let switcher = switcher
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            queue.async {
                do {
                    try switcher.apply(configuration)
                    continuation.resume()
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    /// Applies `configuration` on the caller's thread, after every pending switch.
    func applyNow(_ configuration: AudioService.SessionConfiguration) throws {
        let switcher = switcher
        try queue.sync { try switcher.apply(configuration) }
    }

    /// Returns once every switch requested so far has finished, without blocking.
    func pendingSwitchesFinished() async {
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            queue.async { continuation.resume() }
        }
    }

    /// Blocks until every switch requested so far has finished. For the
    /// synchronous session paths that touch `AVAudioSession` themselves: they
    /// must not run before (or during) a switch requested earlier. Immediate
    /// when nothing is pending.
    func waitForPendingSwitches() {
        queue.sync {}
    }
}
