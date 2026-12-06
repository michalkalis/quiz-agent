//
//  AppScreen+StartSetup.swift
//  HangsTests
//
//  #253 — the start setup before Home: "Who's playing?" with all three
//  answers and nothing picked, the pace swiped back to with "Timed" still
//  picked (the selected row), the sound as the last question, the kids' age
//  after "With kids", then the pace and the sound (four steps), and the Home
//  "How you play" sheet, solo and with kids. 2026-12-02: the first launch's
//  question carries Skip, the AI services note and a disabled Next; a
//  returning player's opens on the last answers; "Audio mode: on" with the
//  microphone explanation and "Allow Microphone" (2026-12-03), and after the
//  microphone was refused; the explanation before a voice quiz when the
//  setup never asked.
//

import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeStartSetup() async -> AnyView {
        switch self {
        case .setupWho:
            AnyView(StartSetupView(whoOptions: StartSetupFlow.Who.allCases, isFirstLaunch: true, actions: .inert))
        case .setupPace:
            Self.setup { flow in
                _ = flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.pick(StartSetupFlow.Pace.fast)
                flow.goBack()
            }
        case .setupSound:
            Self.setup { flow in
                _ = flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.pick(StartSetupFlow.Pace.explained)
            }
        case .setupKidsAge:
            Self.setup { flow in
                _ = flow.pick(StartSetupFlow.Who.kids)
            }
        case .setupKidsPace:
            Self.setup { flow in
                _ = flow.pick(StartSetupFlow.Who.kids)
                _ = flow.pick(FamilyBand.kids7to9)
            }
        case .setupKidsSound:
            Self.setup { flow in
                _ = flow.pick(StartSetupFlow.Who.kids)
                _ = flow.pick(FamilyBand.kids7to9)
                _ = flow.pick(StartSetupFlow.Pace.fast)
            }
        case .setupReturning:
            AnyView(StartSetupView(
                whoOptions: StartSetupFlow.Who.allCases,
                flow: StartSetupFlow(preselected: .init(who: .thisPhone, pace: .explained, sound: .voice)),
                actions: .inert
            ))
        case .setupMicNote:
            Self.setup(asksMicrophone: true) { flow in
                _ = flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.pick(StartSetupFlow.Pace.fast)
                flow.select(.voice)
            }
        case .setupMicOff:
            Self.setup(microphoneRefused: true) { flow in
                _ = flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.pick(StartSetupFlow.Pace.fast)
                flow.select(.quiet)
            }
        case .homePlayStyleSheet:
            Self.sheet(withKids: false)
        case .microphoneExplanation:
            AnyView(MicrophoneExplanationSheet {})
        case .homePlayStyleSheetKids:
            Self.sheet(withKids: true)
        default: preconditionFailure("\(self) is not a start setup screen")
        }
    }

    private static func setup(
        asksMicrophone: Bool = false,
        microphoneRefused: Bool = false,
        _ steps: (inout StartSetupFlow) -> Void
    ) -> AnyView {
        var flow = StartSetupFlow()
        flow.whoOptions = StartSetupFlow.Who.allCases
        steps(&flow)
        return AnyView(StartSetupView(
            whoOptions: StartSetupFlow.Who.allCases,
            flow: flow,
            asksMicrophone: asksMicrophone,
            microphoneRefused: microphoneRefused,
            actions: .inert
        ))
    }

    private static func sheet(withKids: Bool) -> AnyView {
        AnyView(HomePlayStyleSheet(
            language: "sk",
            onChooseLanguage: { _ in },
            difficulty: .constant("random"),
            withKids: .constant(withKids),
            quickGame: .constant(true),
            silentMode: .constant(false),
            questionCount: .constant(8)
        ))
    }
}
