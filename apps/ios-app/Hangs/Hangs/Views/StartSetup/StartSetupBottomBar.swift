//
//  StartSetupBottomBar.swift
//  Hangs
//
//  #253 — the start setup's bottom (founder 2026-12-02: "it must not be only
//  swiping"): one note when the question needs it, the page dots and the
//  ink main button, "Next" or on the last question "Done".
//

import SwiftUI

struct StartSetupBottomBar: View {
    /// The one line above the dots, at most.
    enum Note: Equatable {
        /// The first launch's first question: App Review 5.1.2(i) (#209)
        /// wants the AI services named before first use; moving on is the
        /// consent, as on the old microphone page.
        case aiDisclosure
        /// "Audio mode: on" picked with the microphone never asked for: the
        /// old microphone page's text, before iOS asks (founder 2026-12-03).
        case microphone
        /// The microphone was refused: audio off, and the way to Settings.
        case microphoneOff
    }

    @Environment(\.openURL) private var openURL

    let note: Note?
    let pageCount: Int
    let currentPage: Int
    let isLastStep: Bool
    /// The button raises iOS's microphone prompt under the explanation.
    let asksMicrophone: Bool
    let canGoNext: Bool
    let isAskingMicrophone: Bool
    let onNext: () -> Void

    var body: some View {
        VStack(spacing: Theme.Hangs.Spacing.sm) {
            if let note {
                noteView(note)
            }
            if pageCount > 1 {
                HangsPageIndicator(
                    pageCount: pageCount,
                    currentPage: currentPage,
                    activeColor: Theme.Hangs.Colors.ink,
                    inactiveColor: Theme.Hangs.Colors.track
                )
                .accessibilityIdentifier("setup.steps")
            }
            HangsPrimaryButton(title: buttonTitle, isLoading: isAskingMicrophone, action: onNext)
                .disabled(!canGoNext)
                .accessibilityIdentifier("setup.next")
        }
        .padding(.horizontal, Theme.Hangs.Spacing.md)
        .padding(.bottom, Theme.Hangs.Spacing.sm)
    }

    private var buttonTitle: LocalizedStringKey {
        if asksMicrophone { return "Allow Microphone" }
        return isLastStep ? "Done" : "Next"
    }

    @ViewBuilder
    private func noteView(_ note: Note) -> some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs) {
            switch note {
            case .aiDisclosure:
                caption("Your answers and pack topics are processed by third-party AI services. By continuing, you agree.")
                    .accessibilityIdentifier("setup.aiDisclosure")
                link("Privacy Policy", identifier: "setup.privacyPolicy") { openURL(Config.privacyPolicyURL) }
            case .microphone:
                caption("Trubbo needs microphone access to hear your answers. You can also type them.")
                    .accessibilityIdentifier("setup.micNote")
            case .microphoneOff:
                caption("Voice answers need the mic. Turn it on in Settings, or keep playing by typing your answers.")
                    .accessibilityIdentifier("setup.micOff")
                link("Open Settings", identifier: "setup.openSettings") {
                    if let url = URL(string: "app-settings:") { openURL(url) }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func caption(_ text: LocalizedStringKey) -> some View {
        Text(text)
            .font(.hangsCaption)
            .foregroundStyle(Theme.Hangs.Colors.muted)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func link(_ title: LocalizedStringKey, identifier: String, action: @escaping () -> Void) -> some View {
        Button(title, action: action)
            .font(.hangsCaption.weight(.semibold))
            .foregroundStyle(Theme.Hangs.Colors.ink)
            .frame(minHeight: 44)
            .contentShape(.rect)
            .accessibilityIdentifier(identifier)
    }
}
