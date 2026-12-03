//
//  StartSetupMicrophone.swift
//  Hangs
//
//  #253 (founder 2026-12-03): iOS asks for the microphone only after the
//  app's own explanation. Picking "Audio mode: on" while iOS never asked
//  shows the explanation and turns the bottom button into "Allow
//  Microphone"; only that button raises the system prompt. A refused
//  microphone switches audio off in place, as before.
//

import Foundation

struct StartSetupMicrophone: Equatable {
    enum Phase {
        case notAsked, asking, granted, refused
    }

    /// iOS never asked for the microphone yet.
    let neverAsked: Bool
    private(set) var phase: Phase

    init(neverAsked: Bool, refused: Bool = false) {
        self.neverAsked = neverAsked
        phase = refused ? .refused : .notAsked
    }

    /// The explanation is on screen: "Audio mode: on" is picked and iOS has
    /// not answered yet.
    func explains(_ sound: StartSetupFlow.Sound?) -> Bool {
        neverAsked && sound == .voice && (phase == .notAsked || phase == .asking)
    }

    /// A tap on an answer moves on by itself, except onto the explanation:
    /// the player reads it and goes on with the button.
    func tapMovesOn(_ sound: StartSetupFlow.Sound) -> Bool {
        !explains(sound)
    }

    /// The bottom button raises the system prompt: the explanation was read.
    func buttonAsks(_ sound: StartSetupFlow.Sound?) -> Bool {
        explains(sound) && phase == .notAsked
    }

    mutating func startAsking() {
        phase = .asking
    }

    mutating func answered(granted: Bool) {
        phase = granted ? .granted : .refused
    }
}
