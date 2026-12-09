//
//  AppScreen+Microphone.swift
//  HangsTests
//
//  The app's own explanations before iOS asks for the microphone: before a
//  voice quiz's first question (#253, 2026-12-03) and, with speech
//  recognition, when Voice is turned on at Home (#257.4).
//

import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeMicrophoneExplanation() -> AnyView {
        switch self {
        case .microphoneExplanation: AnyView(MicrophoneExplanationSheet {})
        case .voiceExplanation: AnyView(VoiceExplanationSheet(onContinue: {}, onNotNow: {}))
        default: preconditionFailure("\(self) is not a microphone explanation screen")
        }
    }
}
