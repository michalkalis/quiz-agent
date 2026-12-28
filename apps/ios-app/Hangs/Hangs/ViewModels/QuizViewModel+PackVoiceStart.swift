//
//  QuizViewModel+PackVoiceStart.swift
//  Hangs
//
//  #117: a pack screen shows one Start quiz button (the finished order, or My
//  packs with a single playable pack), and the player can say "Start" there.
//  The word presses THAT button, with that pack; it never starts an ordinary
//  quiz. Same recogniser window, session and conditions as Home's Start
//  (`QuizViewModel+HomeVoiceStart`).
//

import Foundation

/// The screens whose Start quiz button the word can press.
enum PackVoiceScreen: Hashable {
    case myPacks
    /// The order sheet's "Your pack is ready", over Home, Settings or My packs.
    case orderReady
}

/// A Start quiz button the player can see and nothing covers.
struct PackVoiceTarget {
    let packId: String
    /// The button's own action, so the word can never do anything else.
    let play: @MainActor () -> Void
}

extension QuizViewModel {
    /// The pack the spoken "Start" plays now, nil when no pack screen may listen.
    var armedPackStart: (screen: PackVoiceScreen, target: PackVoiceTarget)? {
        guard maySayStartBetweenQuizzes, let front = homeVoiceScreen.packScreen else { return nil }
        // The order sheet can lie over My packs, never the other way round.
        let candidates: [PackVoiceScreen] = front == .myPacks ? [.orderReady, .myPacks] : [.orderReady]
        for screen in candidates {
            if let target = packVoiceTargets[screen] { return (screen, target) }
        }
        return nil
    }

    /// A pack screen reports its button, or nil once it is hidden, covered or
    /// no longer the only one.
    func setPackVoiceTarget(_ target: PackVoiceTarget?, on screen: PackVoiceScreen) {
        let changed = packVoiceTargets[screen]?.packId != target?.packId
        packVoiceTargets[screen] = target
        if changed { homeVoiceScreenChanged() }
    }

    /// "Start" was heard between quizzes: the visible button, a pack's or Home's.
    /// Checked again here, a turn after the match: a screen that closed
    /// meanwhile must not turn the word into another screen's start.
    func startByVoice() {
        guard let armed = armedPackStart else {
            if isHomeStartArmed { startFromHome(byVoice: true) }
            return
        }
        guard homeStartTask == nil else { return }
        armed.target.play()
        homeStartTask = Task { [weak self] in
            await self?.taskBag.task(for: .quizStart)?.value
            self?.homeStartTask = nil
        }
    }

    /// The pack button's look: alive while the app listens for its word.
    func packStartLivingState(on screen: PackVoiceScreen) -> LivingVoiceButtonState {
        armedPackStart?.screen == screen ? spokenStartState : .idle
    }
}
