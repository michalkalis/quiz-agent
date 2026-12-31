//
//  LargeTextStackTests.swift
//  HangsTests
//
//  WHY: the stats and plan retry rows and the Plus card on the round end broke
//  words in the middle at accessibility text sizes. The fix may not move
//  anything at the ordinary sizes (founder, 2026-12-30).
//

@testable import Hangs
import SwiftUI
import Testing
import UIKit

@MainActor
@Suite("Large text stack")
struct LargeTextStackTests {
    private func size(_ view: some View, _ type: DynamicTypeSize) -> CGSize {
        UIHostingController(rootView: view.dynamicTypeSize(type))
            .sizeThatFits(in: CGSize(width: 340, height: 5000))
    }

    @ViewBuilder private var row: some View {
        Text(verbatim: "Štatistiky sa nepodarilo načítať")
            .font(.hangsBodyLG)
            .frame(maxWidth: .infinity, alignment: .leading)
        Text(verbatim: "Skús znova").font(.hangsLabel).fixedSize()
    }

    @Test("Ordinary sizes: identical to a plain row", arguments: [DynamicTypeSize.xSmall, .large, .xxxLarge])
    func plainRow(type: DynamicTypeSize) {
        #expect(size(LargeTextStack(spacing: 8) { row }, type) == size(HStack(spacing: 8) { row }, type))
    }

    @Test("Accessibility sizes: the sentence gets the full width")
    func stacked() {
        let stacked = size(LargeTextStack(spacing: 8) { row }, .accessibility3)
        let vertical = size(VStack(alignment: .leading, spacing: 8) { row }, .accessibility3)
        #expect(stacked == vertical)
        #expect(stacked.height < size(HStack(spacing: 8) { row }, .accessibility3).height)
    }
}
