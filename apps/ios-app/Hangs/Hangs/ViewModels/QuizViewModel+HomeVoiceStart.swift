//
//  QuizViewModel+HomeVoiceStart.swift
//  Hangs
//
//  #257.5 (founder 2026-12-09): on Home the player can say "Start" and the quiz
//  starts as if they tapped Start. The recogniser is the quiz's own command
//  listener (the `.home` window of `VoiceCommandCoordinator`): on-device, no
//  server call, no sound. It listens only while the Voice tile is on, the
//  microphone and speech permissions are ALREADY granted (asking is
//  `HomeVoicePermission`'s job when the tile is switched on, never this
//  feature's), and Home is on screen with nothing over it.
//

import Foundation

/// What the views know about Home's visibility; the view model adds the rest.
struct HomeVoiceScreenState: Equatable {
    /// Home is the visible screen: Play tab, nothing pushed, no sheet or
    /// full-screen cover from the app's root over it. Set by ContentView.
    var homeOnScreen = false
    /// A sheet of Home's own is up (categories, age, microphone, voice
    /// explanation). Set by HomeView.
    var homeSheetUp = false
}

extension QuizViewModel {
    /// Whether the `.home` command window may be open. Every condition is a
    /// reason to stop listening at once; the window sync reads this on each
    /// change (`homeVoiceScreen`, Voice switch, quiz state, scene phase).
    var isHomeStartArmed: Bool {
        guard homeVoiceScreen.homeOnScreen, !homeVoiceScreen.homeSheetUp else { return false }
        guard quizState == .idle, quizScreen == .home, !isStarting else { return false }
        // Voice is the other side of silent mode (`isHomeVoiceOn`).
        guard isHomeVoiceOn else { return false }
        // Never asks: a missing permission just means no listening.
        guard audioService.microphonePermissionStatus == .granted,
              silenceDetectionService.commandAvailability == .ready else { return false }
        // The alerts that sit over Home hold Start too.
        guard questionShortfall == nil, packRestartOffer == nil,
              sharedQuizNotice == nil, extraCategoryNotice == nil else { return false }
        // The kids' Start is dead until a round is chosen.
        return !isFamilyModeOn || familyRound != nil
    }

    /// The Start button's way in, for the tap and the spoken word: one path, so
    /// the guards inside the start (usage limit and paywall, AI consent,
    /// the kids round) can never be skipped by voice. A second call while a
    /// start is under way does nothing (the button is Cancel by then).
    @discardableResult
    func startFromHome(byVoice: Bool = false) -> Task<Void, Never>? {
        guard quizState == .idle, !isStarting, homeStartTask == nil else { return nil }
        guard let started = isFamilyModeOn ? beginFamilyStart() : beginQuizStart() else { return nil }
        if byVoice { trackAnalytics(.homeVoiceStart) }
        homeStartTask = Task { [weak self] in
            await started.value
            self?.homeStartTask = nil
        }
        return started
    }

    /// The living Start button's look: the orb while Home listens, spreading
    /// as the word is recognised, then the mint flash.
    var homeStartLivingState: LivingVoiceButtonState {
        guard voiceCommandCoordinator.currentCommandScreen == .home,
              voiceCommandCoordinator.commandCapturePhase == .listening else { return .idle }
        if let heard = commandHeard, heard.command == .start {
            return heard.hasFired ? .recognized : .recognizing(progress: heard.certainty)
        }
        return .listening
    }

    /// Home asked the window to follow a change of what covers it.
    func homeVoiceScreenChanged() {
        voiceCommandCoordinator.refreshCommandWindow()
    }
}
