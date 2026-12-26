//
//  ResultSoundRow.swift
//  Hangs
//
//  #267 — sound questions: the clip again on the result, and who made it. The
//  credit waits for the result because it could give the answer away.
//

import SwiftUI

struct ResultSoundRow: View {
    let phase: SoundClipPhase
    let playFailed: Bool
    let onPlay: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            PlaySoundButton(look: .quiet, phase: phase, action: onPlay)
                .accessibilityIdentifier("result.playSound")
            if playFailed {
                ReadAloudFailureNote(text: "Can't play the sound right now.", identifier: "result.soundFailed")
            }
        }
    }
}

/// "Sound: About Zoos · CC BY 4.0 · edited", in small type under the source line.
struct ResultSoundCredit: View {
    let credit: MediaCredit
    let onOpenSource: (String) -> Void

    var body: some View {
        if let page = credit.sourcePage {
            Button { onOpenSource(page) } label: { line.underline() }
                .buttonStyle(.plain)
                .accessibilityIdentifier("result.soundCredit")
        } else {
            line.accessibilityIdentifier("result.soundCredit")
        }
    }

    private var line: some View {
        text
            .font(.hangsCaption)
            .foregroundStyle(Theme.Hangs.Colors.muted)
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(.rect)
    }

    private var text: Text {
        let source = [credit.author, credit.license].compactMap(\.self).joined(separator: " · ")
        return credit.changes == nil
            ? Text("Sound: \(source)", comment: "#267: credit of a sound under the result; placeholder is its author and licence, e.g. About Zoos · CC BY 4.0")
            : Text("Sound: \(source) · edited", comment: "#267: as \"Sound: %@\", for a sound we changed (shortened, repeated)")
    }
}
