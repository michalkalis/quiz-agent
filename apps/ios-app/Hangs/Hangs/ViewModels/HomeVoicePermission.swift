//
//  HomeVoicePermission.swift
//  Hangs
//
//  #257.4 (founder 2026-12-08): turning "Voice" on at Home asks for the
//  microphone and speech recognition only now, never before the player chose
//  voice, and always behind the app's own explanation first. Granted: voice
//  turns on. "Not now" or an iOS refusal: voice stays off with a calm line
//  under the tiles; a refusal (iOS asks only once) offers iOS Settings.
//  Already granted: voice just turns on. Players who have voice on are not
//  touched: only the switch from off to on comes through here.
//

import Combine
import Foundation

@MainActor
final class HomeVoicePermission: ObservableObject {
    /// What the line under the tiles says.
    enum Notice: Equatable {
        /// "Not now" on the explanation: nothing was refused, voice is just off.
        case declined
        /// iOS has said no (now or earlier) and will not ask again: Settings.
        case needsSettings
    }

    @Published private(set) var isExplaining = false
    @Published private(set) var notice: Notice?

    private let audio: AudioServiceProtocol
    private let speech: SilenceDetectionServiceProtocol
    private let track: (AnalyticsEvent) -> Void
    private var decision: CheckedContinuation<Bool, Never>?

    init(
        audio: AudioServiceProtocol,
        speech: SilenceDetectionServiceProtocol,
        track: @escaping (AnalyticsEvent) -> Void
    ) {
        self.audio = audio
        self.speech = speech
        self.track = track
    }

    /// The player turned "Voice" on: true when it may switch on now.
    func requestVoiceOn() async -> Bool {
        guard decision == nil else { return false }
        notice = nil
        let microphone = audio.microphonePermissionStatus
        let recognition = speech.commandAvailability
        if microphone == .denied || recognition == .permissionDenied {
            notice = .needsSettings
            return false
        }
        let asksMicrophone = microphone == .undetermined
        let asksRecognition = recognition == .permissionNeeded
        guard asksMicrophone || asksRecognition else { return true }

        guard await explain() else {
            notice = .declined
            return false
        }
        if asksMicrophone {
            let granted = await audio.requestMicrophonePermission()
            track(.micPermissionAsked(source: .homeVoice, granted: granted))
            if !granted { return refused() }
        }
        if asksRecognition {
            let granted = await speech.enableCommands()
            track(.voiceCommandsTurnedOn(source: .homeVoice, result: granted ? .granted : .denied))
            if !granted { return refused() }
        }
        return true
    }

    /// "Continue" on the explanation: iOS asks next.
    func confirmExplanation() {
        resolve(true)
    }

    /// "Not now", or the sheet swiped away.
    func declineExplanation() {
        resolve(false)
    }

    /// Voice was switched off by hand: the line has nothing more to say.
    func clearNotice() {
        notice = nil
    }

    private func explain() async -> Bool {
        track(.homeVoiceExplanation(outcome: .shown))
        isExplaining = true
        return await withCheckedContinuation { decision = $0 }
    }

    private func resolve(_ proceed: Bool) {
        guard let pending = decision else { return }
        decision = nil
        isExplaining = false
        track(.homeVoiceExplanation(outcome: proceed ? .continued : .notNow))
        pending.resume(returning: proceed)
    }

    private func refused() -> Bool {
        notice = .needsSettings
        return false
    }
}
