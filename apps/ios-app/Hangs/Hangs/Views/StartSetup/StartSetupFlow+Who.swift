//
//  StartSetupFlow+Who.swift
//  Hangs
//
//  #253 — how the answers of "Who's playing?" look in the start setup.
//

import SwiftUI

extension StartSetupFlow.Who {
    var title: LocalizedStringKey {
        switch self {
        case .thisPhone: "Classic game"
        case .kids: "With kids"
        case .multiplayer: "Multiplayer"
        }
    }

    var detail: LocalizedStringKey {
        switch self {
        case .thisPhone: "One phone for you or the whole group."
        case .kids: "Easier questions and topics kids enjoy."
        case .multiplayer: "Everyone answers on their own phone."
        }
    }

    var image: Image {
        switch self {
        case .thisPhone: Image(.setupClassic)
        case .kids: Image(.setupKids)
        case .multiplayer: Image(.setupMultiplayer)
        }
    }

    /// When it fits (founder 2026-12-01).
    var tags: [StartSetupTag] {
        switch self {
        case .thisPhone: [.inTheCar, .withFriendsAtTheTable]
        case .kids: [.onTheCouch, .inTheCar]
        case .multiplayer: [.inOneRoom, .fromAfar]
        }
    }
}
