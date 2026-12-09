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
        @State private var autoDemo = true
        @State private var demoStart = Date()

        /// What the simulated speech is doing right now (Auto demo).
        private enum DemoPhase { case listening, recognizing(Double), recognized }

        /// ~8 s loop: listen 2 s, recognise in jumps 0.4 / 0.75 / 1 (jumpy on purpose, like partial words), flash 1 s, back.
        private static func demoPhase(at t: Double) -> DemoPhase {
            switch t.truncatingRemainder(dividingBy: 8) {
            case ..<2: .listening
            case ..<3.2: .recognizing(0.4)
            case ..<4.4: .recognizing(0.75)
            case ..<5.6: .recognizing(1)
            case ..<6.6: .recognized
            default: .listening
            }
        }

        /// A voice-like level: syllable-rate wobble on a slower swell, only while "speaking".
        private static func demoLevel(at t: Double) -> Double {
            let speaking = t.truncatingRemainder(dividingBy: 8) >= 1.2 && t.truncatingRemainder(dividingBy: 8) < 5.6
            guard speaking else { return 0.05 }
            let syllables = 0.5 + 0.5 * sin(t * 13) * sin(t * 4.3 + 1)
            return min(1, 0.2 + 0.7 * abs(syllables) * (0.6 + 0.4 * sin(t * 1.7)))
        }

        private let buttons: [(title: String, role: LivingVoiceButtonRole, hue: LivingVoiceButtonHue)] = [
            ("Answer", .primary, .green), ("Start", .primary, .green),
            ("Next", .secondary, .blue), ("Repeat", .secondary, .violet),
        ]

        var body: some View {
            TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !autoDemo)) { context in
                content(at: context.date.timeIntervalSince(demoStart))
            }
            .background(Theme.Hangs.Colors.bg)
            .preferredColorScheme(scheme == .system ? nil : (scheme == .dark ? .dark : .light))
            .navigationTitle(Text(verbatim: "Voice buttons"))
        }

        private func content(at t: Double) -> some View {
            let demo = autoDemo ? Self.demoPhase(at: t) : nil
            let shownLevel = autoDemo ? Self.demoLevel(at: t) : level
            let listening = LivingVoiceButtonState.listening
            let recognizing: LivingVoiceButtonState
            switch demo {
            case let .recognizing(p): recognizing = .recognizing(progress: p)
            case .recognized: recognizing = .recognized
            case .listening: recognizing = .listening
            case nil: recognizing = .recognizing(progress: progress)
            }
            return ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    controls
                    section("Idle", .idle, level: shownLevel)
                    section("Listening", listening, level: shownLevel)
                    section("Recognizing", recognizing, level: shownLevel)
                    section("Recognized", .recognized, level: shownLevel)
                    section("Disabled", .disabled, level: shownLevel)
                    cardSection(level: shownLevel)
                }
                .padding(16)
            }
        }

        private var controls: some View {
            VStack(alignment: .leading, spacing: 8) {
                Picker(selection: $scheme) {
                    ForEach(Scheme.allCases, id: \.self) { Text(verbatim: $0.rawValue).tag($0) }
                } label: { Text(verbatim: "Appearance") }
                    .pickerStyle(.segmented)
                Toggle(isOn: $autoDemo) { Text(verbatim: "Auto demo") }
                    .accessibilityIdentifier("voiceButtons.autoDemo")
                    .onChange(of: autoDemo) { _, on in if on { demoStart = Date() } }
                slider("Audio level", $level).disabled(autoDemo)
                slider("Recognition progress", $progress).disabled(autoDemo)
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

        private func section(_ name: String, _ state: LivingVoiceButtonState, level: Double) -> some View {
            VStack(alignment: .leading, spacing: 8) {
                Text(verbatim: name).font(.footnote.weight(.semibold)).foregroundStyle(Theme.Hangs.Colors.muted)
                row(state, level: level, onCard: false)
            }
        }

        /// Secondary buttons on a white card take the grey body.
        private func cardSection(level: Double) -> some View {
            VStack(alignment: .leading, spacing: 8) {
                Text(verbatim: "On a card (listening)").font(.footnote.weight(.semibold)).foregroundStyle(Theme.Hangs.Colors.muted)
                row(.listening, level: level, onCard: true)
                    .padding(12)
                    .background(Theme.Hangs.Colors.bgCard, in: RoundedRectangle(cornerRadius: 24))
            }
        }

        private func row(_ state: LivingVoiceButtonState, level: Double, onCard: Bool) -> some View {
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
