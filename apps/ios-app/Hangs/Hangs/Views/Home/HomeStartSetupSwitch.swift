//
//  HomeStartSetupSwitch.swift
//  Hangs
//
//  #253 (founder 2026-12-02): the one way back after "Don't show this
//  again" or after the setup stopped by itself, and the way to stop it.
//

import SwiftUI

struct HomeStartSetupSwitch: View {
    @ObservedObject var gate: StartSetupGate

    var body: some View {
        HangsCard {
            HangsToggleRow(
                label: "Ask at the start of each day",
                isOn: Binding(get: { gate.autoShows }, set: { gate.setAutoShows($0, source: .homeSwitch) })
            )
            .accessibilityIdentifier("home.playStyle.startSetup")
        }
    }
}
