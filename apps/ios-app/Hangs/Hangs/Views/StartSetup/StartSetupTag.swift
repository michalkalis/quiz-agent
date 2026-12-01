//
//  StartSetupTag.swift
//  Hangs
//
//  #253 (founder 2026-12-01): the small "when it fits" tags under a start
//  setup answer, on "Who's playing?" and the sound question only.
//

import SwiftUI

enum StartSetupTag: Hashable {
    case inTheCar, withFriendsAtTheTable, onTheCouch, inOneRoom, fromAfar
    case whileCooking, onAWalk, onPublicTransport, whenOthersSleep

    var title: LocalizedStringKey {
        switch self {
        case .inTheCar: "In the car"
        case .withFriendsAtTheTable: "With friends at the table"
        case .onTheCouch: "On the couch at home"
        case .inOneRoom: "In one room"
        case .fromAfar: "Even from afar"
        case .whileCooking: "While cooking"
        case .onAWalk: "On a walk"
        case .onPublicTransport: "On public transport"
        case .whenOthersSleep: "When others are asleep"
        }
    }
}
