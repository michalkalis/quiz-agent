//
//  LivingVoiceButtonSpeakingCueTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-10): make it obvious the label can be spoken. WHY: a
//  player who does not know the word on the button is also a command must be
//  told in the button itself; and a button whose command is off must not make
//  a promise the app does not keep.
//

import SwiftUI
import Testing
import ViewInspector
@testable import Hangs

@MainActor
@Suite("LivingVoiceButton speaking cue")
struct LivingVoiceButtonSpeakingCueTests {
    // The microphone is inline in the word's single Text run (so the living shimmer
    // crosses both), so it shows up as an image attachment inside the Text, not as a
    // separate Image view.
    private func inspect(_ state: LivingVoiceButtonState) async throws -> (icons: [String], texts: [String]) {
        let view = LivingVoiceButton(title: "Next", state: state, forceStill: true) {}
        var icons: [String] = []
        var texts: [String] = []
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            icons = tree.findAll(ViewType.Text.self).flatMap { text in
                (try? text.images().compactMap { try? $0.inspect().image().actualImage().name() }) ?? []
            }
            texts = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
        }
        return (icons, texts)
    }

    @Test("live (listening or just recognised): a microphone and the word in quotation marks")
    func liveShowsMicAndQuotes() async throws {
        for state in [LivingVoiceButtonState.listening, .recognized] {
            let shown = try await inspect(state)
            #expect(shown.icons.contains("mic.fill"), "\(state): \(shown.icons)")
            #expect(shown.texts.contains { $0.contains("“Next”") }, "\(state): \(shown.texts)")
        }
    }

    @Test("commands off or button disabled: a plain button, no icon, no quotes")
    func plainWhenNotLive() async throws {
        for state in [LivingVoiceButtonState.idle, .disabled] {
            let shown = try await inspect(state)
            #expect(!shown.icons.contains("mic.fill"), "\(state): \(shown.icons)")
            #expect(shown.texts.contains("Next"), "\(state): \(shown.texts)")
            #expect(!shown.texts.contains { $0.contains("“") }, "\(state): \(shown.texts)")
        }
    }

    @Test("the quotation marks follow each language's convention")
    func quoteFormatsPerLanguage() throws {
        let expected = ["en": "“Next”", "sk": "„Next“", "cs": "„Next“", "uk": "«Next»"]
        for (code, quoted) in expected {
            let bundle = try #require(Bundle.main.path(forResource: code, ofType: "lproj").flatMap(Bundle.init(path:)))
            let format = bundle.localizedString(forKey: "Spoken word: %@", value: nil, table: nil)
            #expect(String(format: format, "Next") == quoted, "\(code)")
        }
    }

    // WHY: "Listening…" is the app's status, tapped to end the recording, not a word
    // to say; quoting it with a microphone would invite the player to speak it.
    @Test("the Listening… status button never wears the speaking cue")
    func listeningStatusIsNotQuoted() async throws {
        let view = ListeningAnswerButton(level: RecordingInputLevel()) {}
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            let icons = tree.findAll(ViewType.Image.self).compactMap { try? $0.actualImage().name() }
            let texts = tree.findAll(ViewType.Text.self).compactMap { try? $0.string() }
            #expect(!icons.contains("mic.fill"), "\(icons)")
            #expect(texts.contains("Listening…"), "\(texts)")
        }
    }
}
