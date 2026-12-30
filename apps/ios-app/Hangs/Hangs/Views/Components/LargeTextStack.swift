//
//  LargeTextStack.swift
//  Hangs
//

import SwiftUI

/// A row at every ordinary text size, exactly like `HStack`; at the
/// accessibility text sizes the same children stack, so a sentence beside a
/// short action keeps the full width instead of breaking mid-word.
struct LargeTextStack<Content: View>: View {
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    let spacing: CGFloat
    @ViewBuilder let content: Content

    var body: some View {
        let layout = dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: spacing))
            : AnyLayout(HStackLayout(spacing: spacing))
        layout { content }
    }
}
