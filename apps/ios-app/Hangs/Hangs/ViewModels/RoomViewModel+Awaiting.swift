//
//  RoomViewModel+Awaiting.swift
//  Hangs
//
//  #256.6b: a game together on a custom pack still being made can catch up
//  with it. The room then waits (`awaiting_question`) and every phone shows
//  so. Only the host's phone asks for the next question again: the server
//  serves it once, a retry that finds nothing changes nothing, and a game
//  whose pack ended with nothing left finishes. Guests follow the room.
//

import Foundation
import os

extension RoomViewModel {
    /// The breath between two asks; the server answers each one at once.
    static let awaitingRetryInterval: Duration = .seconds(2)

    /// Starts the host's retries unless they run already, the app is in the
    /// background (`appBecameActive` starts them again) or the player left.
    func startAwaitingRetry() {
        guard isHost, awaitingRetryTask == nil, !isInBackground, !hasLeft else { return }
        awaitingRetryTask = Task { [weak self] in
            while let self, !Task.isCancelled {
                do { try await clock.sleep(for: Self.awaitingRetryInterval) } catch { return }
                guard !Task.isCancelled, screen == .awaitingQuestion, !hasLeft else { return }
                await retryAwaitedQuestion()
            }
        }
    }

    func stopAwaitingRetry() {
        awaitingRetryTask?.cancel()
        awaitingRetryTask = nil
    }

    /// One ask. A question or the end arrives through `apply`, which stops
    /// the retries (`hostReact`).
    private func retryAwaitedQuestion() async {
        guard let roomId = created?.roomId else { return }
        do {
            try apply(await rooms.nextQuestion(roomId: roomId))
        } catch NetworkError.serverError(statusCode: 409, _) {
            // Another ask got there first ("Players are still answering"): the room knows.
            await refresh()
        } catch {
            // Silent on purpose: the screen already says it waits, the next ask
            // follows in a moment and a lasting outage shows the slow-connection
            // line from the room's polls. ✕ always leaves.
            Logger.network.warning("Room awaited-question retry failed: \(error, privacy: .public)")
        }
    }
}
