//
//  ShareSheetPresenter.swift
//  Hangs
//
//  Presents the system share sheet over the first scene's topmost view
//  controller. Used by Settings for the account data export and the voice
//  recordings export (#194 A1 moved it out of SettingsView), and by #232 for
//  a shared quiz, whose link exists only after a server call (a `ShareLink`
//  needs its item before the tap).
//

import UIKit

@MainActor
enum ShareSheetPresenter {
    /// The live analytics client, set once at launch; a no-op until then.
    static var analytics: AnalyticsClient = NoopAnalyticsClient()

    /// `share_sheet_closed` for a sheet that has just closed.
    static func trackClosed(
        content: ShareSheetContent,
        activityType: String?,
        completed: Bool,
        analytics: AnalyticsClient = ShareSheetPresenter.analytics
    ) {
        analytics.track(.shareSheetClosed(
            content: content,
            completed: completed,
            channel: completed ? ShareChannel(activityType: activityType) : nil
        ))
    }

    /// The same sheet, reporting how it closed (quiz link, ranking picture).
    static func present(_ items: [Any], content: ShareSheetContent) {
        show(items) { activityType, completed in
            trackClosed(content: content, activityType: activityType?.rawValue, completed: completed)
        }
    }

    static func present(_ items: [Any]) {
        show(items, onClose: nil)
    }

    private static func show(_ items: [Any], onClose: ((UIActivity.ActivityType?, Bool) -> Void)?) {
        let activityVC = UIActivityViewController(activityItems: items, applicationActivities: nil)
        if let onClose {
            activityVC.completionWithItemsHandler = { type, completed, _, _ in
                Task { @MainActor in onClose(type, completed) }
            }
        }
        guard let windowScene = UIApplication.shared.connectedScenes.first as? UIWindowScene,
              var top = windowScene.windows.first?.rootViewController
        else { return }
        while let presented = top.presentedViewController {
            top = presented
        }
        top.present(activityVC, animated: true)
    }
}
