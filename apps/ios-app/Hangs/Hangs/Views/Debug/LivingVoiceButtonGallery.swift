//
//  LivingVoiceButtonGallery.swift
//  Hangs
//
//  #257.1: DEBUG-only gallery of the living voice buttons. Settings → Developer →
//  Voice buttons. Every state of the four buttons, primary and secondary (on the
//  page and on a card), with sliders standing in for the voice level and the
//  recognition progress, and a light / dark switch. Texts are runtime strings
//  on purpose: this screen adds nothing to the string catalogue.
//

#if DEBUG
    import SwiftUI

    struct LivingVoiceButtonGallery: View {
        private enum Scheme: String, CaseIterable { case system, light, dark }

        @State private var level = 0.5
        @State private var progress = 0.5
        @State private var scheme = Scheme.system

        private let buttons: [(title: String, role: LivingVoiceButtonRole, hue: LivingVoiceButtonHue)] = [
            ("Answer", .primary, .green), ("Start", .primary, .green),
            ("Next", .secondary, .blue), ("Repeat", .secondary, .violet),
        ]

        var body: some View {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    controls
                    section("Idle", .idle)
                    section("Listening", .listening)
                    section("Recognizing", .recognizing(progress: progress))
                    section("Recognized", .recognized)
                    section("Disabled", .disabled)
                    cardSection
                }
                .padding(16)
            }
            .background(Theme.Hangs.Colors.bg)
            .preferredColorScheme(scheme == .system ? nil : (scheme == .dark ? .dark : .light))
            .navigationTitle(Text(verbatim: "Voice buttons"))
        }

        private var controls: some View {
            VStack(alignment: .leading, spacing: 8) {
                Picker(selection: $scheme) {
                    ForEach(Scheme.allCases, id: \.self) { Text(verbatim: $0.rawValue).tag($0) }
                } label: { Text(verbatim: "Appearance") }
                    .pickerStyle(.segmented)
                slider("Audio level", $level)
                slider("Recognition progress", $progress)
            }
            .padding(12)
            .background(Theme.Hangs.Colors.bgCard, in: RoundedRectangle(cornerRadius: 16))
        }

        private func slider(_ name: String, _ value: Binding<Double>) -> some View {
            HStack {
                Text(verbatim: "\(name) \(value.wrappedValue.formatted(.number.precision(.fractionLength(2))))")
                    .font(.footnote)
                Slider(value: value, in: 0 ... 1)
            }
        }

        private func section(_ name: String, _ state: LivingVoiceButtonState) -> some View {
            VStack(alignment: .leading, spacing: 8) {
                Text(verbatim: name).font(.footnote.weight(.semibold)).foregroundStyle(Theme.Hangs.Colors.muted)
                row(state, onCard: false)
            }
        }

        /// Secondary buttons on a white card take the grey body.
        private var cardSection: some View {
            VStack(alignment: .leading, spacing: 8) {
                Text(verbatim: "On a card (listening)").font(.footnote.weight(.semibold)).foregroundStyle(Theme.Hangs.Colors.muted)
                row(.listening, onCard: true)
                    .padding(12)
                    .background(Theme.Hangs.Colors.bgCard, in: RoundedRectangle(cornerRadius: 24))
            }
        }

        private func row(_ state: LivingVoiceButtonState, onCard: Bool) -> some View {
            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
                ForEach(buttons, id: \.title) { item in
                    LivingVoiceButton(
                        title: LocalizedStringKey(item.title), role: item.role, hue: item.hue,
                        state: state, level: level, onCard: onCard, action: {}
                    )
                    .accessibilityIdentifier("voiceButtons.\(item.title.lowercased())")
                }
            }
        }
    }

    #Preview("Voice buttons, light") { NavigationStack { LivingVoiceButtonGallery() }.preferredColorScheme(.light) }
    #Preview("Voice buttons, dark") { NavigationStack { LivingVoiceButtonGallery() }.preferredColorScheme(.dark) }
#endif
