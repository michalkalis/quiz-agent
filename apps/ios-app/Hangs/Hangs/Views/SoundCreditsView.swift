//
//  SoundCreditsView.swift
//  Hangs
//
//  #267 — sound questions: everyone whose sound we use, under which licence.
//  The result card names the author too, but a player who skips the question
//  never sees it, and the licence asks for the credit either way.
//

import SwiftUI

struct SoundCreditsView: View {
    @StateObject private var viewModel: SoundCreditsViewModel

    init(viewModel: @autoclosure @escaping () -> SoundCreditsViewModel) {
        _viewModel = StateObject(wrappedValue: viewModel())
    }

    var body: some View {
        ScrollView {
            content
                .padding(.horizontal, Theme.Hangs.Spacing.md)
                .padding(.vertical, Theme.Hangs.Spacing.lg)
        }
        .background(Theme.Hangs.Colors.bg.ignoresSafeArea())
        .navigationTitle("Sound authors")
        .navigationBarTitleDisplayMode(.inline)
        .task { await viewModel.start() }
    }

    @ViewBuilder
    private var content: some View {
        switch viewModel.state {
        case .loading:
            ProgressView()
                .tint(Theme.Hangs.Colors.action)
                .frame(maxWidth: .infinity)
                .padding(.top, Theme.Hangs.Spacing.xxl)
                .accessibilityIdentifier("soundCredits.loading")
        case .failed:
            VStack(spacing: Theme.Hangs.Spacing.md) {
                message("Couldn't load the sound authors")
                    .accessibilityIdentifier("soundCredits.failed")
                HangsSecondaryButton(title: "Retry", icon: "arrow.clockwise", height: 48) {
                    Task { await viewModel.retry() }
                }
                .accessibilityIdentifier("soundCredits.retry")
            }
        case let .loaded(credits) where credits.isEmpty:
            message("No sounds by other authors yet")
                .accessibilityIdentifier("soundCredits.empty")
        case let .loaded(credits):
            list(credits)
        }
    }

    private func list(_ credits: [MediaCredit]) -> some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            Text("Some sounds in the questions were made by other people. Tap an author to open the page the sound comes from.")
                .font(.hangsBody)
                .foregroundStyle(Theme.Hangs.Colors.muted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, Theme.Hangs.Spacing.md)
            HangsCard {
                VStack(spacing: 0) {
                    ForEach(Array(credits.enumerated()), id: \.offset) { index, credit in
                        if index > 0 { HangsDivider() }
                        SoundCreditRow(credit: credit)
                            .accessibilityIdentifier("soundCredits.author.\(index)")
                    }
                }
            }
        }
    }

    private func message(_ text: LocalizedStringKey) -> some View {
        Text(text)
            .font(.hangsLabel)
            .foregroundStyle(Theme.Hangs.Colors.ink)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
            .padding(.top, Theme.Hangs.Spacing.xxl)
    }
}

/// "About Zoos / CC BY 4.0 · edited", opening the page the sound comes from.
private struct SoundCreditRow: View {
    let credit: MediaCredit
    @Environment(\.openURL) private var openURL

    var body: some View {
        if let page = credit.sourcePage.flatMap(URL.init(string:)) {
            // a11y-id: call-site — the list numbers its rows
            Button { openURL(page) } label: { label(showsChevron: true) }
                .buttonStyle(.plain)
                .accessibilityAddTraits(.isLink)
        } else {
            label(showsChevron: false)
                .accessibilityElement(children: .combine)
        }
    }

    private func label(showsChevron: Bool) -> some View {
        HStack(spacing: Theme.Hangs.Spacing.xs) {
            VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.xxs / 2) {
                author
                    .font(HangsRowStyle.labelFont)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                licence
                    .font(.hangsCaption)
                    .foregroundStyle(Theme.Hangs.Colors.muted)
            }
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            if showsChevron {
                Image(systemName: "chevron.right")
                    .font(.hangsCaption.weight(.semibold))
                    .foregroundStyle(Theme.Hangs.Colors.mutedFaint)
            }
        }
        .padding(HangsRowStyle.padding)
        .frame(minHeight: HangsRowStyle.minHeight)
        .contentShape(.rect)
    }

    private var author: Text {
        if let author = credit.author { Text(verbatim: author) } else { Text("Unknown author") }
    }

    private var licence: Text {
        let licence = credit.license ?? ""
        return credit.changes == nil
            ? Text(verbatim: licence)
            : Text("\(licence) · edited", comment: "#267: licence of a sound we changed (shortened, repeated); placeholder is the licence, e.g. CC BY 4.0")
    }
}

#if DEBUG
    #Preview {
        NavigationStack {
            SoundCreditsView(viewModel: SoundCreditsViewModel(service: MockNetworkService()))
        }
    }
#endif
