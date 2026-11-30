//
//  AppScreen+StartSetup.swift
//  HangsTests
//
//  #253 — the start setup before Home: "Who's playing?" with all three
//  answers and nothing picked, the pace with "Fast" picked (the selected row
//  and the enabled Next), the sound as the last question, the sound after
//  "With kids" (two steps), and the Home "How you play" sheet, solo and with
//  kids.
//

import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeStartSetup() async -> AnyView {
        switch self {
        case .setupWho:
            AnyView(StartSetupView(whoOptions: StartSetupFlow.Who.allCases) { _ in })
        case .setupPace:
            Self.setup { flow in
                flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.advance()
                flow.pick(StartSetupFlow.Pace.fast)
            }
        case .setupSound:
            Self.setup { flow in
                flow.pick(StartSetupFlow.Who.thisPhone)
                _ = flow.advance()
                flow.pick(StartSetupFlow.Pace.explained)
                _ = flow.advance()
            }
        case .setupKidsSound:
            Self.setup { flow in
                flow.pick(StartSetupFlow.Who.kids)
                _ = flow.advance()
            }
        case .homePlayStyleSheet:
            Self.sheet(withKids: false)
        case .homePlayStyleSheetKids:
            Self.sheet(withKids: true)
        default: preconditionFailure("\(self) is not a start setup screen")
        }
    }

    private static func setup(_ steps: (inout StartSetupFlow) -> Void) -> AnyView {
        var flow = StartSetupFlow()
        flow.whoOptions = StartSetupFlow.Who.allCases
        steps(&flow)
        return AnyView(StartSetupView(whoOptions: StartSetupFlow.Who.allCases, flow: flow) { _ in })
    }

    private static func sheet(withKids: Bool) -> AnyView {
        AnyView(HomePlayStyleSheet(
            withKids: .constant(withKids),
            quickGame: .constant(true),
            silentMode: .constant(false),
            questionCount: .constant(8)
        ))
    }
}
