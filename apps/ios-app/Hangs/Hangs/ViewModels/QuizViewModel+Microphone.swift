//
//  QuizViewModel+Microphone.swift
//  Hangs
//
//  #253 (founder 2026-12-03): "the microphone is asked through our own
//  screen first, with the explanation". A voice quiz started while iOS never
//  asked shows the app's explanation and waits; "Allow Microphone" on it
//  lets the system prompt come. Cancelling the start closes it.
//

import Foundation

extension QuizViewModel {
    /// Shows the explanation and returns once it is acknowledged or the
    /// start is cancelled.
    func explainMicrophone() async {
        await withTaskCancellationHandler {
            await withCheckedContinuation { continuation in
                microphoneExplanationAcknowledged = continuation
                showsMicrophoneExplanation = true
            }
        } onCancel: {
            Task { @MainActor in self.acknowledgeMicrophoneExplanation() }
        }
    }

    /// "Allow Microphone" on the explanation: iOS asks next.
    func acknowledgeMicrophoneExplanation() {
        showsMicrophoneExplanation = false
        microphoneExplanationAcknowledged?.resume()
        microphoneExplanationAcknowledged = nil
    }
}
