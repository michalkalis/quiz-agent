//
//  DailyRewardLine.swift
//  Hangs
//
//  #248.3: the one muted line on the daily round end that tells what playing
//  earned today. Home no longer shows the left count (#253, 2026-12-01).
//

import SwiftUI

struct DailyRewardLine: View {
    let left: Int
    /// #256 voice-only limit: the reward is extra voice answers today.
    var voiceOnly = false

    var body: some View {
        line
            .font(.hangsBody)
            .foregroundStyle(Theme.Hangs.Colors.muted)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var line: Text {
        voiceOnly
            ? Text("As a reward you get \(left) extra voice answers today.")
            : Text("As a reward you get \(left) extra questions today.")
    }
}
