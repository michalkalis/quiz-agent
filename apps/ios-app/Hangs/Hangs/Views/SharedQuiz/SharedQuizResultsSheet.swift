//
//  SharedQuizResultsSheet.swift
//  Hangs
//
//  #232: the comparison of a link that is not played (again): the sender
//  opening their own link to see how friends did, or a friend opening one
//  already played. The same ranking as on the round end (4A).
//

import SwiftUI

struct SharedQuizResultsSheet: View {
    @Environment(\.dismiss) private var dismiss
    @StateObject private var share: SharedQuizShareModel

    init(network: NetworkServiceProtocol, token: String) {
        _share = StateObject(wrappedValue: SharedQuizShareModel(network: network, source: nil, token: token, displayName: nil))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.md) {
            HStack {
                Text("Quiz results")
                    .font(.hangsHeading)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .frame(maxWidth: .infinity, alignment: .leading)
                Button("Done") { dismiss() }
                    .font(.hangsButton)
                    .foregroundStyle(Theme.Hangs.Colors.ink)
                    .accessibilityIdentifier("sharedQuiz.results.done")
            }
            ScrollView {
                if share.loadFailed {
                    Text(verbatim: SharedQuizUnavailable.notFound.message)
                        .font(.hangsBody)
                        .foregroundStyle(Theme.Hangs.Colors.muted)
                        .frame(maxWidth: .infinity, alignment: .leading)
                } else if share.rows.isEmpty, share.hasLoaded {
                    // A pack sent from Home has no sender score, so until a
                    // friend finishes it the server lists nobody.
                    VStack(alignment: .leading, spacing: Theme.Hangs.Spacing.sm) {
                        // #254.15: the link flew off, the podium is still empty
                        // (docs/design/illustrations/app-states/); decorative.
                        Image(decorative: "state-results-waiting")
                            .resizable()
                            .scaledToFit()
                            .frame(width: Metrics.drawingWidth, height: Metrics.drawingHeight)
                            .accessibilityHidden(true)
                        Text("No one has finished this quiz yet.")
                            .font(.hangsBody)
                            .foregroundStyle(Theme.Hangs.Colors.muted)
                            .accessibilityIdentifier("sharedQuiz.results.empty")
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                } else if share.rows.isEmpty {
                    ProgressView()
                        .frame(maxWidth: .infinity)
                        .padding(.top, Theme.Hangs.Spacing.xl)
                } else {
                    SharedQuizRankingCard(rows: share.rows)
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .padding(Theme.Hangs.Spacing.md)
        .presentationDetents([.medium, .large])
        .background(Theme.Hangs.Colors.bgSheet)
        .task { await share.loadResults().value }
    }

    private enum Metrics {
        /// The drawing at 4/3 of its 96x72 canvas.
        static let drawingWidth: CGFloat = 128
        static let drawingHeight: CGFloat = 96
    }
}
